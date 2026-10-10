//! Publishing domain events to NATS.
//!
//! The `events` collection in MongoDB is the record of what a run did. This is
//! the notification that it just happened, so a reader does not have to poll
//! to find out. The division decides everything else here.
//!
//! Publishing never fails the caller. By the time we are called the event is
//! already written to MongoDB, so returning an error would abandon a research
//! run that had in fact made progress, because a notification bus was
//! unreachable. Failures are logged at warn and swallowed.
//!
//! Without `NATS_URL` the publisher is inert and `record_stage` behaves exactly
//! as it did before this existed. That is the common case: a single-machine
//! deployment has nothing to fan out to.
//!
//! Subjects are `eurepraxis.<EventName>.<research_id>`, matching
//! `eurepraxis_bus` on the Python side, so a subscriber can watch one kind of
//! event across runs (`eurepraxis.DocumentParsed.*`) or one run entirely
//! (`eurepraxis.*.run-20261008-1823`).

use std::sync::Arc;

use serde_json::json;
use tokio::sync::OnceCell;

/// The connection, opened once per process on first publish.
///
/// `OnceCell` rather than a lock around an `Option`: a failed connection is
/// cached as `None` so a run with fourteen stages does not spend two seconds
/// timing out against an unreachable bus fourteen times over.
static CONNECTION: OnceCell<Option<Arc<async_nats::Client>>> = OnceCell::const_new();

/// Where an event is published.
pub fn subject(event: &str, research_id: &str) -> String {
    format!("eurepraxis.{}.{}", token(event), token(research_id))
}

/// One subject token, with anything structural removed.
///
/// `.` separates tokens and `*` and `>` are wildcards, so an id carrying one
/// would publish somewhere other than where a subscriber is listening.
fn token(value: &str) -> String {
    let cleaned: String = value
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
                c
            } else {
                '_'
            }
        })
        .collect();
    let trimmed = cleaned.trim_matches('_');
    if trimmed.is_empty() {
        "unknown".to_string()
    } else {
        trimmed.to_string()
    }
}

async fn client() -> Option<Arc<async_nats::Client>> {
    CONNECTION
        .get_or_init(|| async {
            let url = std::env::var("NATS_URL").ok().filter(|u| !u.is_empty())?;
            match async_nats::ConnectOptions::new()
                .name("eurepraxis-ingestion")
                // A publisher must not hold up a research run waiting for a bus.
                .connection_timeout(std::time::Duration::from_secs(2))
                .connect(&url)
                .await
            {
                Ok(connection) => Some(Arc::new(connection)),
                Err(e) => {
                    tracing::warn!("event bus unavailable at {url}: {e}");
                    None
                }
            }
        })
        .await
        .clone()
}

/// Announce one stage event. Returns whether it actually went out.
///
/// The caller is not expected to check: the event is already in MongoDB, and
/// this is the notification, not the record.
pub async fn publish(
    event: &str,
    research_id: &str,
    stage: &str,
    status: &str,
    detail: Option<&str>,
) -> bool {
    let Some(connection) = client().await else {
        return false;
    };

    let payload = json!({
        "event": event,
        "research_id": research_id,
        "stage": stage,
        "status": status,
        "detail": detail,
        "timestamp": chrono::Utc::now().to_rfc3339(),
    });

    if let Err(e) = connection
        .publish(subject(event, research_id), payload.to_string().into())
        .await
    {
        tracing::warn!("could not publish {event} for {research_id}: {e}");
        return false;
    }

    // `publish` only queues: it returns Ok once the message is in the client's
    // write buffer, so without this the CLI could finish a run and exit with
    // the last stage's event never written to the socket — reported sent and
    // silently dropped. Stage events are rare enough (a dozen or so per run)
    // that a round trip each is free, and it makes the return value mean what
    // it says.
    if let Err(e) = connection.flush().await {
        tracing::warn!("could not flush {event} for {research_id}: {e}");
        return false;
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_subject_names_the_event_and_the_run() {
        assert_eq!(
            subject("DocumentParsed", "run-20261008-1823"),
            "eurepraxis.DocumentParsed.run-20261008-1823"
        );
    }

    #[test]
    fn a_separator_in_an_id_cannot_move_the_subject() {
        // Left alone, "a.b" would publish one token deeper than any
        // subscriber is listening, and the event would be silently lost.
        assert_eq!(subject("Parsed", "run.1"), "eurepraxis.Parsed.run_1");
        assert_eq!(subject("Parsed", "run 1"), "eurepraxis.Parsed.run_1");
    }

    #[test]
    fn a_wildcard_in_an_id_cannot_widen_the_subject() {
        assert_eq!(subject("Parsed", "*"), "eurepraxis.Parsed.unknown");
        assert_eq!(subject("Parsed", ">"), "eurepraxis.Parsed.unknown");
    }

    #[test]
    fn an_empty_id_still_produces_a_valid_subject() {
        // Three tokens either way: a subject with an empty token is rejected
        // by the server, which would turn a bad id into a publish failure.
        assert_eq!(subject("Parsed", ""), "eurepraxis.Parsed.unknown");
        assert_eq!(subject("", ""), "eurepraxis.unknown.unknown");
    }

    /// Run against a real broker with:
    ///   NATS_URL=nats://127.0.0.1:4222 cargo test -p eurepraxis-ingestion \
    ///     publishes_to_a_real_bus -- --ignored --nocapture
    ///
    /// Ignored by default because it needs the NATS container. It exists
    /// because the subject names here and in `eurepraxis_bus` are two
    /// implementations of one convention, and only a round trip proves they
    /// agree; a unit test on `subject` cannot.
    #[tokio::test]
    #[ignore = "needs a NATS broker"]
    async fn publishes_to_a_real_bus() {
        assert!(
            publish(
                "DocumentParsed",
                "run-rust-1",
                "parse",
                "done",
                Some("412 passages")
            )
            .await,
            "NATS_URL must point at a running broker for this test"
        );
    }

    #[tokio::test]
    async fn publishing_without_a_bus_configured_is_inert() {
        // Safe to assert on: the test binary inherits no NATS_URL, and this
        // is the path every single-machine deployment takes.
        if std::env::var("NATS_URL").is_ok() {
            return;
        }
        assert!(!publish("DocumentParsed", "run-1", "parse", "done", None).await);
    }
}
