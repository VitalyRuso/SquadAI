import unittest
from tools.cluster_sim import Node, route


class SchedulerSimulationTests(unittest.TestCase):
    def test_owner_priority(self):
        self.assertEqual(route([Node('A', frozenset({'chat'}), 'gaming', 4)], 'chat'), ('gaming', None))

    def test_warm_node(self):
        nodes = [Node('A', frozenset({'chat'}), 'available', 2), Node('B', frozenset({'chat'}), 'available', 1, warm=frozenset({'chat'}))]
        self.assertEqual(route(nodes, 'chat'), ('running', 'B'))

    def test_incompatible(self):
        self.assertEqual(route([Node('A', frozenset({'chat'}), 'available', 1)], 'image'), ('missing_model', None))

    def test_wake_requires_permission_and_relay(self):
        for allowed, online in [(False, True), (True, False), (False, False)]:
            self.assertEqual(route([Node('A', frozenset({'chat'}), 'sleeping', wake_allowed=allowed, relay_online=online)], 'chat'), ('unavailable', None))
        self.assertEqual(route([Node('A', frozenset({'chat'}), 'sleeping', wake_allowed=True, relay_online=True)], 'chat'), ('waking_node', 'A'))

    def test_busy(self):
        self.assertEqual(route([Node('A', frozenset({'chat'}), 'processing')], 'chat'), ('busy', None))

    def test_offline(self):
        self.assertEqual(route([Node('A', frozenset({'chat'}), 'offline', 9)], 'chat'), ('unavailable', None))


if __name__ == '__main__':
    unittest.main()
