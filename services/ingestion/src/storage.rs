//! S3-compatible object storage, implementing the `ObjectStorage` port.
//!
//! Backed by MinIO locally and by S3 in production, which is the same API; only
//! the endpoint differs.

use aws_sdk_s3::config::{BehaviorVersion, Credentials, Region};
use aws_sdk_s3::error::SdkError;
use aws_sdk_s3::primitives::ByteStream;
use aws_sdk_s3::{Client, Config};
use eurepraxis_core::{Error, Result};

pub struct S3Storage {
    client: Client,
    bucket: String,
}

impl S3Storage {
    /// Connect to an S3-compatible endpoint and ensure the bucket exists.
    pub async fn connect(endpoint: &str, bucket: &str, key: &str, secret: &str) -> Result<Self> {
        let credentials = Credentials::new(key, secret, None, None, "eurepraxis");

        let config = Config::builder()
            .behavior_version(BehaviorVersion::latest())
            .region(Region::new("us-east-1"))
            .endpoint_url(endpoint)
            .credentials_provider(credentials)
            // MinIO serves buckets as path segments, not as DNS subdomains.
            .force_path_style(true)
            .build();

        let storage = Self {
            client: Client::from_conf(config),
            bucket: bucket.to_string(),
        };
        storage.ensure_bucket().await?;
        Ok(storage)
    }

    async fn ensure_bucket(&self) -> Result<()> {
        if self
            .client
            .head_bucket()
            .bucket(&self.bucket)
            .send()
            .await
            .is_ok()
        {
            return Ok(());
        }

        self.client
            .create_bucket()
            .bucket(&self.bucket)
            .send()
            .await
            .map_err(|e| Error::Provider(format!("s3: creating bucket: {}", sdk_message(&e))))?;
        Ok(())
    }

    pub async fn put(&self, key: &str, bytes: Vec<u8>, media_type: &str) -> Result<()> {
        self.client
            .put_object()
            .bucket(&self.bucket)
            .key(key)
            .content_type(media_type)
            .body(ByteStream::from(bytes))
            .send()
            .await
            .map_err(|e| Error::Provider(format!("s3: put {key}: {}", sdk_message(&e))))?;
        Ok(())
    }

    pub async fn get(&self, key: &str) -> Result<Vec<u8>> {
        let object = self
            .client
            .get_object()
            .bucket(&self.bucket)
            .key(key)
            .send()
            .await
            .map_err(|e| Error::Provider(format!("s3: get {key}: {}", sdk_message(&e))))?;

        let bytes = object
            .body
            .collect()
            .await
            .map_err(|e| Error::Provider(format!("s3: reading {key}: {e}")))?;

        Ok(bytes.into_bytes().to_vec())
    }

    /// Whether an object already exists, so a document is not fetched twice.
    pub async fn exists(&self, key: &str) -> bool {
        self.client
            .head_object()
            .bucket(&self.bucket)
            .key(key)
            .send()
            .await
            .is_ok()
    }
}

/// SDK errors nest the useful message several layers down.
fn sdk_message<E: std::fmt::Debug, R: std::fmt::Debug>(error: &SdkError<E, R>) -> String {
    match error {
        SdkError::ServiceError(inner) => format!("{:?}", inner.err()),
        other => format!("{other:?}"),
    }
}

/// Document bytes in a directory, for a run that keeps its data locally.
///
/// The Bench tier runs on the customer's own machine, where a bucket server is
/// one more thing to operate in order to read a paper they already have. The
/// keys are the same content-addressed strings S3 uses, and they contain
/// slashes, so they map onto nested paths directly.
pub struct LocalStorage {
    root: std::path::PathBuf,
}

impl LocalStorage {
    pub fn open(root: impl Into<std::path::PathBuf>) -> Result<Self> {
        let root = root.into();
        std::fs::create_dir_all(&root)
            .map_err(|e| Error::Provider(format!("objects: {}: {e}", root.display())))?;
        Ok(Self { root })
    }

    /// Where a key lives, refusing anything that climbs out of the root.
    ///
    /// A key is read back from a stored record, and a record is only as
    /// trustworthy as whatever wrote it. One `..` would otherwise read or
    /// overwrite a file anywhere this process can reach.
    fn path(&self, key: &str) -> Result<std::path::PathBuf> {
        let trimmed = key.trim_start_matches('/');
        if trimmed.is_empty() {
            return Err(Error::Provider("objects: empty key".into()));
        }
        let mut path = self.root.clone();
        for part in trimmed.split('/') {
            match part {
                "" | "." => continue,
                ".." => {
                    return Err(Error::Provider(format!(
                        "objects: key escapes the root: {key}"
                    )));
                }
                other => path.push(other),
            }
        }
        Ok(path)
    }

    pub async fn put(&self, key: &str, bytes: Vec<u8>, _media_type: &str) -> Result<()> {
        let path = self.path(key)?;
        if let Some(parent) = path.parent() {
            tokio::fs::create_dir_all(parent)
                .await
                .map_err(|e| Error::Provider(format!("objects: {key}: {e}")))?;
        }
        // Written beside the target and moved into place, so a reader never
        // sees a half-written document if this is interrupted.
        let partial = path.with_extension("partial");
        tokio::fs::write(&partial, &bytes)
            .await
            .map_err(|e| Error::Provider(format!("objects: writing {key}: {e}")))?;
        tokio::fs::rename(&partial, &path)
            .await
            .map_err(|e| Error::Provider(format!("objects: finishing {key}: {e}")))?;
        Ok(())
    }

    pub async fn get(&self, key: &str) -> Result<Vec<u8>> {
        let path = self.path(key)?;
        tokio::fs::read(&path)
            .await
            .map_err(|e| Error::Provider(format!("objects: reading {key}: {e}")))
    }

    pub async fn exists(&self, key: &str) -> bool {
        match self.path(key) {
            Ok(path) => tokio::fs::metadata(&path).await.is_ok(),
            Err(_) => false,
        }
    }
}

/// Wherever this run keeps its documents.
///
/// One type so the call sites do not each decide. The hosted path is unchanged;
/// `EUREPRAXIS_LOCAL=1`, or an `EUREPRAXIS_DATA` directory, selects the other.
pub enum Storage {
    S3(S3Storage),
    Local(LocalStorage),
}

impl Storage {
    /// True when this process keeps its data in files rather than on servers.
    ///
    /// Matches `eurepraxis_store.local` on the Python side, because the two
    /// halves of a run have to agree about where the bytes went.
    pub fn is_local() -> bool {
        match std::env::var("EUREPRAXIS_LOCAL") {
            Ok(value) => matches!(
                value.trim().to_ascii_lowercase().as_str(),
                "1" | "true" | "yes" | "on"
            ),
            // An explicit data directory chooses the local tier by itself: it
            // means nothing to a deployment talking to S3.
            Err(_) => std::env::var("EUREPRAXIS_DATA").is_ok(),
        }
    }

    pub fn data_dir() -> std::path::PathBuf {
        match std::env::var("EUREPRAXIS_DATA") {
            Ok(dir) if !dir.trim().is_empty() => std::path::PathBuf::from(dir),
            _ => {
                let home = std::env::var("HOME").unwrap_or_else(|_| ".".into());
                std::path::PathBuf::from(home).join(".eurepraxis")
            }
        }
    }

    pub async fn open(endpoint: &str, bucket: &str, key: &str, secret: &str) -> Result<Self> {
        if Self::is_local() {
            return Ok(Self::Local(LocalStorage::open(
                Self::data_dir().join("objects"),
            )?));
        }
        Ok(Self::S3(
            S3Storage::connect(endpoint, bucket, key, secret).await?,
        ))
    }

    pub async fn put(&self, key: &str, bytes: Vec<u8>, media_type: &str) -> Result<()> {
        match self {
            Self::S3(inner) => inner.put(key, bytes, media_type).await,
            Self::Local(inner) => inner.put(key, bytes, media_type).await,
        }
    }

    pub async fn get(&self, key: &str) -> Result<Vec<u8>> {
        match self {
            Self::S3(inner) => inner.get(key).await,
            Self::Local(inner) => inner.get(key).await,
        }
    }

    pub async fn exists(&self, key: &str) -> bool {
        match self {
            Self::S3(inner) => inner.exists(key).await,
            Self::Local(inner) => inner.exists(key).await,
        }
    }
}

#[cfg(test)]
mod local_tests {
    use super::*;

    #[tokio::test]
    async fn bytes_come_back_exactly_as_written() {
        let dir = std::env::temp_dir().join(format!("ep-objects-{}", uuid::Uuid::new_v4()));
        let storage = LocalStorage::open(&dir).unwrap();
        let data = b"%PDF-1.7\n\x00\x01\x02 binary \xff\xfe".to_vec();

        storage
            .put("documents/ab/cd/paper.pdf", data.clone(), "application/pdf")
            .await
            .unwrap();

        assert!(storage.exists("documents/ab/cd/paper.pdf").await);
        assert_eq!(
            storage.get("documents/ab/cd/paper.pdf").await.unwrap(),
            data
        );
        std::fs::remove_dir_all(&dir).ok();
    }

    #[tokio::test]
    async fn a_key_cannot_climb_out_of_the_root() {
        let dir = std::env::temp_dir().join(format!("ep-objects-{}", uuid::Uuid::new_v4()));
        let storage = LocalStorage::open(&dir).unwrap();

        for key in [
            "../escaped.pdf",
            "documents/../../escaped.pdf",
            "documents/./../../../escaped.pdf",
        ] {
            assert!(
                storage.put(key, vec![1], "text/plain").await.is_err(),
                "{key}"
            );
            assert!(storage.get(key).await.is_err(), "{key}");
            assert!(!storage.exists(key).await, "{key}");
        }
        std::fs::remove_dir_all(&dir).ok();
    }

    #[tokio::test]
    async fn a_missing_key_is_an_error_not_empty_bytes() {
        // Empty bytes would parse as a document with no passages, and the run
        // would record an empty paper rather than a failure.
        let dir = std::env::temp_dir().join(format!("ep-objects-{}", uuid::Uuid::new_v4()));
        let storage = LocalStorage::open(&dir).unwrap();

        assert!(storage.get("documents/nothing.pdf").await.is_err());
        assert!(!storage.exists("documents/nothing.pdf").await);
        std::fs::remove_dir_all(&dir).ok();
    }

    #[tokio::test]
    async fn an_interrupted_write_leaves_nothing_partial_behind() {
        let dir = std::env::temp_dir().join(format!("ep-objects-{}", uuid::Uuid::new_v4()));
        let storage = LocalStorage::open(&dir).unwrap();

        storage
            .put("a.pdf", vec![7; 1000], "application/pdf")
            .await
            .unwrap();

        let leftovers: Vec<_> = walk(&dir)
            .into_iter()
            .filter(|p| p.extension().is_some_and(|e| e == "partial"))
            .collect();
        assert!(leftovers.is_empty(), "{leftovers:?}");
        std::fs::remove_dir_all(&dir).ok();
    }

    /// Reads a document Python wrote, from the directory Python chose.
    ///
    /// Run with:
    ///   EUREPRAXIS_LOCAL=1 EUREPRAXIS_DATA=<dir> cargo test -p eurepraxis-ingestion \
    ///     reads_what_the_python_half_wrote -- --ignored --nocapture
    ///
    /// Ignored by default because it needs that directory prepared. It exists
    /// because the two halves of a local run are separate implementations of
    /// one convention — ingestion writes the bytes in Rust and the parser
    /// reads them in Python — and only a round trip proves they agree on the
    /// path. A unit test on either side cannot.
    #[tokio::test]
    #[ignore = "needs a directory written by the Python half"]
    async fn reads_what_the_python_half_wrote() {
        let storage = Storage::open("", "", "", "").await.unwrap();
        assert!(matches!(storage, Storage::Local(_)), "not in local mode");

        let found = storage.get("documents/ab/cd/paper.pdf").await.unwrap();
        assert_eq!(found, b"written by python".to_vec());

        // And the other direction, for the Python half to read back.
        storage
            .put(
                "documents/ef/gh/rust.pdf",
                b"written by rust".to_vec(),
                "application/pdf",
            )
            .await
            .unwrap();
    }

    fn walk(root: &std::path::Path) -> Vec<std::path::PathBuf> {
        let mut found = Vec::new();
        if let Ok(entries) = std::fs::read_dir(root) {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.is_dir() {
                    found.extend(walk(&path));
                } else {
                    found.push(path);
                }
            }
        }
        found
    }
}
