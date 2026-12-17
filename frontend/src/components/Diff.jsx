// Line diff (LCS) so a person can see exactly what an AI change does before approving it.
function diffLines(a, b) {
  const x = a.split('\n')
  const y = b.split('\n')
  const m = x.length
  const n = y.length
  const dp = Array.from({ length: m + 1 }, () => new Array(n + 1).fill(0))
  for (let i = m - 1; i >= 0; i--) for (let j = n - 1; j >= 0; j--) dp[i][j] = x[i] === y[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
  const out = []
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (x[i] === y[j]) { out.push([' ', x[i]]); i++; j++ } else if (dp[i + 1][j] >= dp[i][j + 1]) { out.push(['-', x[i++]]) } else { out.push(['+', y[j++]]) }
  }
  while (i < m) out.push(['-', x[i++]])
  while (j < n) out.push(['+', y[j++]])
  return out
}

export default function Diff({ name, before = '', after = '' }) {
  const lines = diffLines(before, after)
  return (
    <div className="stack" style={{ gap: 6 }}>
      <span className="mono small">{name}</span>
      <pre className="diff mono" aria-label={`Changes to ${name}`}>
        {lines.map(([t, l], k) => (
          <div key={k} className={t === '+' ? 'add' : t === '-' ? 'del' : ''}>{t} {l}</div>
        ))}
      </pre>
    </div>
  )
}
