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
