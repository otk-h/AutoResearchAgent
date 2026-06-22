"""
Mediator + Observer pattern for inter-agent communication.

``EventBus`` is a singleton mediator that decouples agents completely:
agents never hold references to each other; they communicate solely
through topic-based publish/subscribe messaging.

Topic convention
----------------
Topics follow a dotted-path pattern so subscribers can filter precisely::

    node.<node_id>.started
    node.<node_id>.finished
    node.<node_id>.failed
    workflow.started
    workflow.completed
    workflow.failed
    system.error
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Callable, Optional

from utils.logger import setup_logger

logger = setup_logger("Workflow.EventBus")

# Type aliases
Callback = Callable[[dict], None]
Condition = Callable[[dict], bool]
SubscriberRecord = tuple[str, Callback, Optional[Condition]]
#   (subscriber_id, callback, condition_fn)


class EventBus:
    """Singleton mediator for agent communication.

    Agents subscribe to topics they care about and publish messages to
    topics they produce.  The bus routes messages according to one of
    three modes (see ``publish()``).

    Usage::

        bus = EventBus()
        bus.subscribe("node.a.finished", on_a_done, subscriber_id="listener1")
        bus.publish("node.a.finished", {"status": "ok"})
    """

    _instance: Optional["EventBus"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "EventBus":
        """Thread-safe singleton: only one EventBus ever exists."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        # _subscriptions[topic] = [(subscriber_id, callback, condition_fn), ...]
        self._subscriptions: dict[str, list[SubscriberRecord]] = defaultdict(list)
        self._rw_lock = threading.RLock()  # re-entrant for publish-during-callback
        logger.debug("EventBus singleton initialized")

    # ------------------------------------------------------------------
    # Subscription management
    # ------------------------------------------------------------------

    def subscribe(
        self,
        topic: str,
        callback: Callback,
        subscriber_id: str = "",
    ) -> None:
        """Register a callback for *topic*.

        Args:
            topic: The topic string (e.g. ``"node.search.finished"``).
            callback: A callable ``f(data: dict) -> None`` invoked on publish.
            subscriber_id: Optional human-readable ID (useful for
                point-to-point routing and ``unsubscribe()``).  If empty,
                ``id(callback)`` is used as a fallback.

        Raises:
            ValueError: If *callback* is not callable.
        """
        if not callable(callback):
            raise ValueError("callback must be callable")

        sid = subscriber_id or str(id(callback))

        with self._rw_lock:
            # Avoid duplicate subscriptions for the same ID on the same topic.
            existing = self._subscriptions.get(topic, [])
            for rec in existing:
                if rec[0] == sid:
                    logger.warning(
                        "Subscriber '%s' is already subscribed to topic '%s' — skipping",
                        sid, topic,
                    )
                    return
            self._subscriptions[topic].append((sid, callback, None))
            logger.debug(
                "Subscribed '%s' to topic '%s' (total subscribers: %d)",
                sid, topic, len(self._subscriptions[topic]),
            )

    def unsubscribe(self, topic: str, subscriber_id: str) -> None:
        """Remove a subscriber from *topic*.

        Args:
            topic: The topic to unsubscribe from.
            subscriber_id: The ID used during ``subscribe()``.

        Raises:
            KeyError: If the subscriber is not found on *topic*.
        """
        with self._rw_lock:
            records = self._subscriptions.get(topic, [])
            new_records = [r for r in records if r[0] != subscriber_id]
            if len(new_records) == len(records):
                raise KeyError(
                    f"Subscriber '{subscriber_id}' not found on topic '{topic}'"
                )
            if new_records:
                self._subscriptions[topic] = new_records
            else:
                del self._subscriptions[topic]
            logger.debug(
                "Unsubscribed '%s' from topic '%s' (remaining: %d)",
                subscriber_id, topic, len(new_records),
            )

    # ------------------------------------------------------------------
    # Publishing
    # ------------------------------------------------------------------

    def publish(
        self,
        topic: str,
        data: dict,
        mode: str = "broadcast",
        target_ids: Optional[list[str]] = None,
        condition: Optional[Condition] = None,
    ) -> None:
        """Publish a message to *topic*.

        Args:
            topic: The topic to publish to.
            data: Payload dict forwarded to every matched callback.
            mode: Routing strategy:

                - ``"broadcast"`` (default): Deliver to **all** subscribers
                  of *topic* regardless of their ``subscriber_id``.
                - ``"point_to_point"``: Deliver **only** to subscribers
                  whose ``subscriber_id`` appears in *target_ids*.
                - ``"conditional"``: Deliver **only** to subscribers
                  whose condition function (registered at subscribe-time)
                  returns ``True`` for *data*.  If an explicit *condition*
                  argument is also passed, it is combined with logical AND.

            target_ids: Required when *mode* is ``"point_to_point"``;
                ignored otherwise.
            condition: Optional additional condition callable used in
                ``"conditional"`` mode.  Must accept ``(data: dict) -> bool``.

        Raises:
            ValueError: If *mode* is ``"point_to_point"`` and *target_ids*
                is ``None`` or empty.
        """
        if mode == "point_to_point" and (target_ids is None or len(target_ids) == 0):
            raise ValueError(
                "target_ids must be provided for point_to_point mode"
            )

        with self._rw_lock:
            records = self._subscriptions.get(topic, [])
            if not records:
                logger.debug(
                    "No subscribers for topic '%s' — message dropped", topic
                )
                return

            delivered = 0
            target_set = set(target_ids) if target_ids else set()

            for sid, callback, sub_condition in records:
                if mode == "point_to_point":
                    if sid not in target_set:
                        continue
                elif mode == "conditional":
                    # Evaluate subscriber's own condition first, then any
                    # ad-hoc condition passed to publish().
                    if sub_condition is not None and not sub_condition(data):
                        continue
                    if condition is not None and not condition(data):
                        continue

                # broadcast mode: deliver to everyone (no filtering)
                try:
                    callback(data)
                    delivered += 1
                except Exception:
                    logger.exception(
                        "Error in subscriber '%s' callback for topic '%s'",
                        sid, topic,
                    )

            logger.debug(
                "Published to topic '%s' (%s mode): %d/%d subscribers notified",
                topic, mode, delivered, len(records),
            )

    # ------------------------------------------------------------------
    # Housekeeping
    # ------------------------------------------------------------------

    def clear(self) -> None:
        """Remove **all** subscriptions from every topic.

        Useful for resetting the bus between test runs.
        """
        with self._rw_lock:
            count = sum(len(v) for v in self._subscriptions.values())
            self._subscriptions.clear()
            logger.debug("EventBus cleared — removed %d subscription(s)", count)

    @property
    def topic_count(self) -> int:
        """Return the number of distinct topics with active subscriptions."""
        with self._rw_lock:
            return len(self._subscriptions)

    @property
    def subscriber_count(self) -> int:
        """Return the total number of subscription records across all topics."""
        with self._rw_lock:
            return sum(len(v) for v in self._subscriptions.values())

    def get_subscribers(self, topic: str) -> list[str]:
        """Return the subscriber IDs registered for *topic*."""
        with self._rw_lock:
            return [r[0] for r in self._subscriptions.get(topic, [])]
