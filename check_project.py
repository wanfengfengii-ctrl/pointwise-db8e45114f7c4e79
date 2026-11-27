"""Run this project's full unittest suite and the dual-bench verification demo."""
import sys
import tempfile
import unittest
from pathlib import Path

from samples.pair_demo import run_pair_day
from tests.http_fixture import LocalProof


def _run_pair_demo():
    with tempfile.TemporaryDirectory() as directory:
        with LocalProof(Path(directory) / 'verify.sqlite3') as service:
            run_pair_day(service)


def main():
    suite = unittest.defaultTestLoader.discover('tests', top_level_dir='.')
    if suite.countTestCases():
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    else:
        print('No tests discovered in tests/', file=sys.stderr)
        result = unittest.TestResult()
    for status, failed_cases in (
        ('FAIL', (test for test, _ in result.failures)),
        ('ERROR', (test for test, _ in result.errors)),
        ('UNEXPECTED_SUCCESS', result.unexpectedSuccesses),
    ):
        for test in failed_cases:
            print(f'{status} {test.id()}')
    successful = result.testsRun > 0 and result.wasSuccessful()
    print(f'TEST SUMMARY total={result.testsRun} failures={len(result.failures)} '
          f'errors={len(result.errors)} skipped={len(result.skipped)} '
          f'expected_failures={len(result.expectedFailures)} '
          f'unexpected_successes={len(result.unexpectedSuccesses)} '
          f'result={"PASS" if successful else "FAIL"}')
    if not successful:
        return 1
    print('PAIR VERIFICATION: running dual-bench blue-late and same-color scenarios')
    _run_pair_demo()
    print('PAIR VERIFICATION: PASS (red brush retained; same-color brushes distinguished)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
