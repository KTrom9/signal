export const SIGNAL_SCORE_VERSION = '1.0.0';

export const SIGNAL_WEIGHTS = Object.freeze({
  marketMovement: 25,
  lineValue: 20,
  handicapperPerformance: 20,
  handicapperAgreement: 20,
  bettingSplits: 10,
  recentPerformance: 5
});

export function signalRating(score) {
  if (score == null || !Number.isFinite(score)) return 'Unavailable';
  if (score >= 90) return 'Elite';
  if (score >= 80) return 'Strong';
  if (score >= 70) return 'Favorable';
  if (score >= 60) return 'Moderate';
  return 'Weak';
}

export function calculateSignalScore(factors = {}) {
  let points = 0;
  let coverage = 0;

  const breakdown = {};

  for (const [key, weight] of Object.entries(SIGNAL_WEIGHTS)) {
    const raw = factors[key];

    const available =
      typeof raw === 'number' &&
      Number.isFinite(raw) &&
      raw >= 0 &&
      raw <= 100;

    const value = available ? raw : null;
    const contribution = available
      ? (value / 100) * weight
      : 0;

    if (available) coverage += weight;
    points += contribution;

    breakdown[key] = {
      value,
      weight,
      points: Number(contribution.toFixed(2)),
      available
    };
  }

  const score = coverage > 0
    ? Math.round(points)
    : null;

  return {
    version: SIGNAL_SCORE_VERSION,
    score,
    rating: signalRating(score),
    coverage,
    breakdown
  };
}

export function rankSignalCandidates(candidates = []) {
  return candidates
    .map(candidate => ({
      ...candidate,
      intelligence: calculateSignalScore(candidate.factors)
    }))
    .filter(candidate => candidate.intelligence.score !== null)
    .sort((a, b) =>
      b.intelligence.score - a.intelligence.score ||
      b.intelligence.coverage - a.intelligence.coverage ||
      String(a.id).localeCompare(String(b.id))
    );
}

// Same weights; unavailable evidence is not a negative vote.
export function calculateAvailableSignalScore(factors={}){
 const result=calculateSignalScore(factors);

 const coverage=Object.entries(SIGNAL_WEIGHTS)
  .reduce((sum,[key,weight])=>
   Number.isFinite(factors[key])?sum+weight:sum,0);

 const points=Object.entries(SIGNAL_WEIGHTS)
  .reduce((sum,[key,weight])=>
   Number.isFinite(factors[key])
    ?sum+Math.max(0,Math.min(100,factors[key]))*weight/100
    :sum,0);

 const score=coverage
  ?Math.round(points*100/coverage)
  :null;

 return {
  ...result,
  score,
  coverage,
  rating:score===null?null:signalRating(score)
 };
}
