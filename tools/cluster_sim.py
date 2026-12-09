"""Deterministic, side-effect-free scheduler example; not a production scheduler."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Node:
    name: str
    capabilities: frozenset[str]
    status: str
    slots: int = 0
    wake_allowed: bool = False
    relay_online: bool = False
    warm: frozenset[str] = frozenset()


def route(nodes: list[Node], capability: str) -> tuple[str, str | None]:
    compatible = [n for n in nodes if capability in n.capabilities]
    ready = [n for n in compatible if n.status == 'available' and n.slots > 0]
    if ready:
        selected = min(ready, key=lambda n: (capability not in n.warm, -n.slots, n.name))
        return 'running', selected.name
    wakeable = [n for n in compatible if n.status == 'sleeping' and n.wake_allowed and n.relay_online]
    if wakeable:
        return 'waking_node', min(wakeable, key=lambda n: n.name).name
    if not compatible:
        return 'missing_model', None
    if any(n.status in {'available', 'processing', 'draining'} for n in compatible):
        return 'busy', None
    if any(n.status == 'gaming' for n in compatible):
        return 'gaming', None
    return 'unavailable', None


if __name__ == '__main__':
    nodes = [Node('RX 9070 XT', frozenset({'expert', 'image'}), 'gaming'),
             Node('RTX 5070 Ti', frozenset({'chat', 'code'}), 'available', 1, warm=frozenset({'chat'})),
             Node('RX 6950 XT', frozenset({'expert', 'chat'}), 'sleeping', wake_allowed=True, relay_online=True),
             Node('GTX 1650', frozenset({'chat'}), 'available', 1)]
    print('SquadAI scheduler simulation (synthetic states; no network or power operations)')
    for capability in ('chat', 'code', 'expert', 'image', 'video'):
        print(f'{capability:8} -> {route(nodes, capability)}')
