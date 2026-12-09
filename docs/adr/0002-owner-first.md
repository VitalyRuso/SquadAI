# ADR 0002 — Owner-first scheduling

Status: proposed

Owners opt in per device and define wake, gaming, idle and night policies. Gaming or manual pause takes precedence over queue priority. Use measured model capabilities and free VRAM, not GPU brand or total cluster VRAM. Prefer warm models, bounded per-user queues and fair turns. Wake at most one suitable authorized node per coordination window. A disconnected relay is not evidence that a device can be woken.

Consequences: lower availability during gaming; predictable user-visible waiting; no surprise shutdowns. Benchmark before enabling multiple GPU slots.
