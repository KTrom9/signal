import test from 'node:test';
import assert from 'node:assert/strict';

import {
  SIGNAL_WEIGHTS,
  calculateSignalScore,
  rankSignalCandidates,
  signalRating
} from '../lib/signal-score.mjs';

test('weights total 100', () => {
  assert.equal(
    Object.values(SIGNAL_WEIGHTS)
      .reduce((a, b) => a + b, 0),
    100
  );
});

test('calculates illustrative Signal Score of 84', () => {
  const result = calculateSignalScore({
    marketMovement: 88,
    lineValue: 85,
    handicapperPerformance: 80,
    handicapperAgreement: 85,
    bettingSplits: 80,
    recentPerformance: 80
  });

  assert.equal(result.score, 84);
  assert.equal(result.rating, 'Strong');
  assert.equal(result.coverage, 100);
});

test('missing data cannot inflate score', () => {
  const result = calculateSignalScore({
    marketMovement: 100
  });

  assert.equal(result.score, 25);
  assert.equal(result.coverage, 25);
});

test('no data returns unavailable', () => {
  const result = calculateSignalScore({});

  assert.equal(result.score, null);
  assert.equal(result.rating, 'Unavailable');
});

test('invalid inputs are ignored', () => {
  const result = calculateSignalScore({
    marketMovement: Infinity,
    lineValue: -10,
    handicapperAgreement: 200,
    bettingSplits: '100'
  });

  assert.equal(result.score, null);
});

test('agreement contributes up to 20 points', () => {
  const result = calculateSignalScore({
    handicapperAgreement: 100
  });

  assert.equal(result.score, 20);
});

test('ranks strongest candidate first', () => {
  const ranked = rankSignalCandidates([
    { id: 'a', factors: { marketMovement: 20 } },
    { id: 'b', factors: { marketMovement: 90 } }
  ]);

  assert.equal(ranked[0].id, 'b');
});

test('rating boundaries are consistent', () => {
  assert.equal(signalRating(90), 'Elite');
  assert.equal(signalRating(84), 'Strong');
  assert.equal(signalRating(75), 'Favorable');
  assert.equal(signalRating(65), 'Moderate');
  assert.equal(signalRating(59), 'Weak');
});
