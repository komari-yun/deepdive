import unittest

from inventory import apply_discount, low_stock, total_value

ITEMS = [
    {"name": "연필", "price": 500, "qty": 10},
    {"name": "공책", "price": 2000, "qty": 3},
    {"name": "지우개", "price": 300, "qty": 0},
]


class InventoryTest(unittest.TestCase):
    def test_total_value(self):
        self.assertEqual(total_value(ITEMS), 500 * 10 + 2000 * 3 + 300 * 0)

    def test_low_stock(self):
        self.assertEqual(low_stock(ITEMS), ["공책", "지우개"])

    def test_apply_discount(self):
        self.assertEqual(apply_discount(2000, 15), 1700.0)


if __name__ == "__main__":
    unittest.main()
