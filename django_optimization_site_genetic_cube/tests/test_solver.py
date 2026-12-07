"""Regression tests for combined constraints and simplex tableau trace shape."""
from itertools import combinations, product
import random
import unittest

from optimizer.solver import (
    DEFAULT_BUDGET,
    DEFAULT_PRODUCTS,
    DEFAULT_STAFF,
    evaluate,
    exact_solve,
    genetic_algorithm_solve,
)


class ExactSolverRegressionTests(unittest.TestCase):
    def _assert_matches_enumeration(self, products, budget, staff, constraints):
        result = exact_solve(products, budget, staff, constraints)
        feasible = [
            evaluate(bits, products, budget, staff, constraints)
            for bits in product((0, 1), repeat=len(products))
        ]
        feasible = [item for item in feasible if item['feasible']]
        expected = max(feasible, key=lambda item: item['profit']) if feasible else None

        self.assertIsNotNone(result['best'], f'No result for constraints={constraints}')
        self.assertIsNotNone(expected)
        self.assertAlmostEqual(result['best']['profit'], expected['profit'], places=5)

        # Every displayed simplex snapshot must be rectangular. This prevents
        # malformed tables when a branch introduces artificial variables.
        for node in result['trace']:
            for event in node['simplex_steps']:
                snapshots = []
                if 'tableau' in event:
                    snapshots.append(event['tableau'])
                if 'before' in event:
                    snapshots.append(event['before'])
                if 'after' in event:
                    snapshots.append(event['after'])
                for snapshot in snapshots:
                    width = len(snapshot['columns'])
                    for row in snapshot['rows']:
                        self.assertEqual(len(row['values']), width)

    def test_every_combination_of_five_constraints(self):
        ids = (1, 2, 3, 4, 5)
        for size in range(len(ids) + 1):
            for selected in combinations(ids, size):
                with self.subTest(constraints=selected):
                    self._assert_matches_enumeration(
                        DEFAULT_PRODUCTS, DEFAULT_BUDGET, DEFAULT_STAFF, selected
                    )


    def test_genetic_history_is_complete_and_monotone(self):
        result = genetic_algorithm_solve(
            DEFAULT_PRODUCTS, DEFAULT_BUDGET, DEFAULT_STAFF, [1, 4, 5],
            population_size=12, generations=8, crossover_rate=0.8,
            mutation_rate=0.1, elite_count=2,
        )
        self.assertEqual(len(result['history']), 9)  # generation 0 + 8 steps
        profits = [row['best_profit'] for row in result['history']]
        self.assertTrue(all(profits[i] <= profits[i + 1] for i in range(len(profits) - 1)))
        self.assertIsNotNone(result['best'])
        self.assertTrue(result['best']['feasible'])
        for row in result['history']:
            self.assertEqual(len(row['best_x']), 6)
            self.assertTrue(all(bit in (0, 1) for bit in row['best_x']))

        # Improvement trajectory starts with the initial generation and then
        # contains only strictly larger objective values. Each point contains
        # only generation, objective, and the full six-bit chromosome vector.
        points = result['improvement_points']
        self.assertGreaterEqual(len(points), 1)
        self.assertEqual(points[0]['generation'], 0)
        point_profits = [point['objective'] for point in points]
        self.assertTrue(all(point_profits[i] < point_profits[i + 1] for i in range(len(point_profits) - 1)))
        history_by_generation = {row['generation']: row for row in result['history']}
        for point in points:
            self.assertEqual(set(point), {'generation', 'objective', 'x'})
            self.assertEqual(len(point['x']), 6)
            self.assertTrue(all(bit in (0, 1) for bit in point['x']))
            self.assertEqual(point['objective'], history_by_generation[point['generation']]['best_profit'])

        # The 3D encoding is a bijection from six-bit chromosomes to the
        # complete 4x4x4 lattice, and a population snapshot exists per generation.
        self.assertEqual(len(result['population_snapshots']), len(result['history']))
        self.assertEqual(len(result['solution_space']), 64)
        coordinates = {tuple(point['cube']) for point in result['solution_space']}
        self.assertEqual(len(coordinates), 64)
        self.assertEqual(coordinates, set(product(range(4), repeat=3)))
        for snapshot, row in zip(result['population_snapshots'], result['history']):
            self.assertEqual(snapshot['generation'], row['generation'])
            self.assertEqual(sum(item['count'] for item in snapshot['observed']), snapshot['population_size'])
            by_bits = {''.join(str(bit) for bit in item['x']): item for item in snapshot['observed']}
            best_bits = ''.join(str(bit) for bit in snapshot['best_x'])
            self.assertIn(best_bits, by_bits)
            for bits, item in by_bits.items():
                self.assertEqual(len(bits), 6)
                self.assertEqual(len(item['x']), 6)
                self.assertGreater(item['count'], 0)

        # Every skipped generation must be tied with or worse than the last
        # retained point; a non-improving generation never enters the trace.
        retained_generations = {point['generation'] for point in points}
        previous = None
        for row in result['history']:
            objective = row['best_profit']
            if previous is None or objective > previous:
                self.assertIn(row['generation'], retained_generations)
                previous = objective
            else:
                self.assertNotIn(row['generation'], retained_generations)


    def test_genetic_cube_is_complete_for_every_constraint_combination(self):
        ids = (1, 2, 3, 4, 5)
        expected_coordinates = set(product(range(4), repeat=3))
        for size in range(len(ids) + 1):
            for selected in combinations(ids, size):
                with self.subTest(constraints=selected):
                    result = genetic_algorithm_solve(
                        DEFAULT_PRODUCTS, DEFAULT_BUDGET, DEFAULT_STAFF, selected,
                        population_size=6, generations=2, crossover_rate=0.7,
                        mutation_rate=0.08, elite_count=1,
                    )
                    self.assertEqual(len(result['solution_space']), 64)
                    self.assertEqual(
                        {tuple(point['cube']) for point in result['solution_space']},
                        expected_coordinates,
                    )
                    self.assertEqual(len(result['population_snapshots']), 3)
                    for snapshot in result['population_snapshots']:
                        self.assertEqual(sum(item['count'] for item in snapshot['observed']), 6)
                        self.assertIn(
                            ''.join(map(str, snapshot['best_x'])),
                            {''.join(map(str, item['x'])) for item in snapshot['observed']},
                        )

    def test_custom_data_with_combined_constraints(self):
        rng = random.Random(20261012)
        combinations_to_check = ([1, 2], [1, 4, 5], [1, 2, 3, 4, 5], [1, 3, 5])
        for index in range(16):
            products = [
                {
                    'name': f'П{i + 1}',
                    'cost': rng.randint(0, 2100),
                    'staff': rng.randint(0, 42),
                    'profit': rng.randint(-1500, 9500),
                }
                for i in range(6)
            ]
            selected = combinations_to_check[index % len(combinations_to_check)]
            with self.subTest(case=index, constraints=selected):
                self._assert_matches_enumeration(
                    products, rng.randint(0, 6000), rng.randint(0, 120), selected
                )


if __name__ == '__main__':
    unittest.main()
