from __future__ import annotations

from pathlib import Path

from visionguard_edge.event_outbox import EventOutbox


def test_event_outbox_persists_pending_events_without_credentials(tmp_path: Path) -> None:
    path = tmp_path / "outbox.sqlite3"
    outbox = EventOutbox(path)
    created = outbox.enqueue(
        edge_event_id="edge-event-1",
        payload={
            "edge_event_id": "edge-event-1",
            "camera_id": "camera-1",
            "event_type": "person",
            "confidence": 0.9,
        },
        snapshot_path=str(tmp_path / "snapshot.jpg"),
    )
    duplicate = outbox.enqueue(
        edge_event_id="edge-event-1",
        payload={"edge_event_id": "edge-event-1"},
    )

    reloaded = EventOutbox(path)
    events = reloaded.pending()

    assert created is True
    assert duplicate is False
    assert len(events) == 1
    assert events[0].edge_event_id == "edge-event-1"
    assert "credential" not in path.read_bytes().decode("latin-1").lower()


def test_event_outbox_status_transitions(tmp_path: Path) -> None:
    outbox = EventOutbox(tmp_path / "outbox.sqlite3")
    outbox.enqueue(edge_event_id="edge-event-2", payload={"edge_event_id": "edge-event-2"})
    outbox.mark_failed("edge-event-2", "temporary outage")

    failed = outbox.pending()[0]
    outbox.mark_sent("edge-event-2")

    assert failed.status == "failed"
    assert failed.attempts == 1
    assert outbox.count_pending() == 0
