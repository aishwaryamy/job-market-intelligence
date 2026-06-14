import { useState, useCallback, useEffect } from 'react'
import { analyzeResume, getTrends, getStats, triggerIngest } from './api/client'

// ── Small components ────────────────────────────────────────────────────────

function SkillTag({ children, variant = 'default' }) {
  const styles = {
    default: 'bg-blue-50 text-blue-700 border-blue-100',
    green: 'bg-green-50 text-green-700 border-green-100',
    red: 'bg-red-50 text-red-700 border-red-100',
    amber: 'bg-amber-50 text-amber-700 border-amber-100',
  }
  return (
    <span className={`inline-flex items-center px-2.5 py-1 rounded-md text-xs font-mono border ${styles[variant]}`}>
      {children}
    </span>
  )
}

function SeverityBadge({ severity }) {
  const map = {
    high: { label: 'High priority', cls: 'bg-red-50 text-red-700' },
    medium: { label: 'Medium', cls: 'bg-amber-50 text-amber-700' },
    low: { label: 'Nice to have', cls: 'bg-gray-100 text-gray-600' },
  }
  const { label, cls } = map[severity] || map.medium
  return <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${cls}`}>{label}</span>
}

function StatCard({ label, value }) {
  return (
    <div className="bg-surface-2 rounded-lg p-4 text-center">
      <div className="text-2xl font-semibold text-brand-600">{value.toLocaleString()}</div>
      <div className="text-xs text-gray-500 mt-1">{label}</div>
    </div>
  )
}

// ── Upload zone ─────────────────────────────────────────────────────────────

function UploadZone({ onAnalyze, loading }) {
  const [dragOver, setDragOver] = useState(false)
  const [file, setFile] = useState(null)

  const handleDrop = useCallback((e) => {
    e.preventDefault()
    setDragOver(false)
    const f = e.dataTransfer.files[0]
    if (f?.name.endsWith('.pdf')) setFile(f)
  }, [])

  const handleFile = (e) => {
    const f = e.target.files[0]
    if (f) setFile(f)
  }

  return (
    <div className="card max-w-xl mx-auto text-center">
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-xl p-10 transition-colors cursor-pointer
          ${dragOver ? 'border-brand-500 bg-brand-50' : 'border-gray-200 hover:border-brand-300'}`}
        onClick={() => document.getElementById('resume-input').click()}
      >
        <div className="text-4xl mb-3">📄</div>
        {file ? (
          <div>
            <p className="font-medium text-gray-800">{file.name}</p>
            <p className="text-sm text-gray-500 mt-1">{(file.size / 1024).toFixed(0)} KB</p>
          </div>
        ) : (
          <div>
            <p className="font-medium text-gray-700">Drop your resume PDF here</p>
            <p className="text-sm text-gray-400 mt-1">or click to browse</p>
          </div>
        )}
        <input
          id="resume-input"
          type="file"
          accept=".pdf"
          className="hidden"
          onChange={handleFile}
        />
      </div>
      <button
        className="btn-primary mt-4 w-full"
        disabled={!file || loading}
        onClick={() => onAnalyze(file)}
      >
        {loading ? (
          <span className="flex items-center justify-center gap-2">
            <span className="animate-spin">⏳</span> Analyzing your resume…
          </span>
        ) : (
          'Analyze my resume →'
        )}
      </button>
      <p className="text-xs text-gray-400 mt-3">
        Your resume is never stored — analysis runs and data is discarded.
      </p>
    </div>
  )
}

// ── Results dashboard ───────────────────────────────────────────────────────

function ResultsDashboard({ result }) {
  const [tab, setTab] = useState('summary')

  const tabs = [
    { id: 'summary', label: 'Summary' },
    { id: 'gaps', label: `Gaps (${result.skill_gaps.length})` },
    { id: 'companies', label: `Companies (${result.matched_companies.length})` },
    { id: 'plan', label: 'Learning Plan' },
    { id: 'jobs', label: `Open Roles (${result.similar_jobs.length})` },
  ]

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div className="card">
        <div className="flex items-center gap-3 mb-4">
          <span className="text-2xl">🧠</span>
          <h2 className="text-xl font-semibold">Your Market Intelligence Report</h2>
        </div>
        <p className="text-gray-700 leading-relaxed">{result.summary}</p>

        {result.skills_you_have.length > 0 && (
          <div className="mt-4">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">
              Your market-ready strengths
            </p>
            <div className="flex flex-wrap gap-2">
              {result.skills_you_have.map(s => (
                <SkillTag key={s} variant="green">{s}</SkillTag>
              ))}
            </div>
          </div>
        )}

        {result.skills_to_add.length > 0 && (
          <div className="mt-4">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">
              Top skills to add now
            </p>
            <div className="flex flex-wrap gap-2">
              {result.skills_to_add.map(s => (
                <SkillTag key={s} variant="red">{s}</SkillTag>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-surface-2 p-1 rounded-xl">
        {tabs.map(t => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`flex-1 py-2 px-3 rounded-lg text-sm font-medium transition-all
              ${tab === t.id ? 'bg-white text-brand-700 shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === 'gaps' && (
        <div className="space-y-3">
          {result.skill_gaps.length === 0 ? (
            <p className="text-gray-500 text-center py-8">No significant gaps detected!</p>
          ) : result.skill_gaps.map((gap, i) => (
            <div key={i} className="card flex items-start gap-4">
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="font-mono font-medium text-gray-800">{gap.skill}</span>
                  <SeverityBadge severity={gap.gap_severity} />
                  {gap.related_to_your_stack && (
                    <span className="text-xs text-brand-600">⚡ builds on your stack</span>
                  )}
                </div>
                <p className="text-sm text-gray-600">{gap.why_it_matters}</p>
                <p className="text-xs text-gray-400 mt-1">
                  {gap.market_mentions} mentions in job postings
                </p>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'companies' && (
        <div className="space-y-3">
          {result.matched_companies.map((co, i) => (
            <div key={i} className="card flex items-center gap-4">
              <div className="w-10 h-10 rounded-lg bg-brand-50 flex items-center justify-center
                             text-brand-700 font-semibold text-sm flex-shrink-0">
                {i + 1}
              </div>
              <div className="flex-1">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{co.company}</span>
                  <span className="text-sm font-semibold text-brand-600">{co.fit_score}% match</span>
                </div>
                <p className="text-sm text-gray-500 mt-0.5">{co.why}</p>
              </div>
              {/* Fit bar */}
              <div className="w-24 h-2 bg-gray-100 rounded-full flex-shrink-0">
                <div
                  className="h-full bg-brand-500 rounded-full"
                  style={{ width: `${co.fit_score}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'plan' && (
        <div className="space-y-3">
          {result.recommendations.map((rec, i) => (
            <div key={i} className="card">
              <div className="flex items-start justify-between mb-2">
                <div className="flex items-center gap-2">
                  <span className="text-lg font-mono font-medium text-gray-800">{rec.skill}</span>
                  <SeverityBadge severity={rec.priority} />
                </div>
                <span className="text-xs text-gray-400">{rec.estimated_weeks}w to learn</span>
              </div>
              <p className="text-sm text-gray-600 mb-3">{rec.why}</p>
              <div>
                <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-1">Resources</p>
                <ul className="space-y-1">
                  {rec.resources.map((r, j) => (
                    <li key={j} className="text-sm text-gray-600 flex items-center gap-1.5">
                      <span className="text-brand-400">→</span> {r}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'jobs' && (
        <div className="space-y-3">
          {result.similar_jobs.length === 0 ? (
            <p className="text-gray-500 text-center py-8">
              No matching open roles found yet — add more companies to the scraper.
            </p>
          ) : result.similar_jobs.map((job, i) => (
            <div key={i} className="card">
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-medium text-gray-800">{job.title}</p>
                  <p className="text-sm text-gray-500 mt-0.5">
                    {job.location || 'Location not specified'}
                    {job.remote && ' · Remote'}
                    {' · via '}{job.source}
                  </p>
                </div>
                {job.source_url && (
                  <a
                    href={job.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-brand-600 text-sm font-medium hover:underline flex-shrink-0"
                  >
                    View →
                  </a>
                )}
              </div>
              {job.skills.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mt-3">
                  {job.skills.map(s => <SkillTag key={s}>{s}</SkillTag>)}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'summary' && (
        <div className="space-y-4">
          <div className="card">
            <h3 className="font-semibold mb-3">Trending skills right now</h3>
            <div className="flex flex-wrap gap-2">
              {result.trending_skills.slice(0, 20).map(s => (
                <div key={s.skill} className="flex items-center gap-1.5">
                  <SkillTag variant="default">{s.skill}</SkillTag>
                  <span className="text-xs text-gray-400">{s.mention_count}</span>
                </div>
              ))}
            </div>
          </div>
          {result.errors.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
              <p className="text-sm font-medium text-amber-800 mb-1">Notes</p>
              {result.errors.map((e, i) => (
                <p key={i} className="text-sm text-amber-700">{e}</p>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ── Main App ─────────────────────────────────────────────────────────────────

export default function App() {
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [stats, setStats] = useState(null)
  const [ingesting, setIngesting] = useState(false)

  useEffect(() => {
    getStats().then(setStats).catch(() => {})
  }, [])

  const handleAnalyze = async (file) => {
    setLoading(true)
    setError(null)
    try {
      const data = await analyzeResume(file)
      setResult(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Analysis failed. Make sure the API is running.')
    } finally {
      setLoading(false)
    }
  }

  const handleIngest = async () => {
    setIngesting(true)
    try {
      await triggerIngest()
      alert('Ingestion started! Check the backend logs. This takes ~5-10 min.')
    } catch {
      alert('Ingest failed — check that the API is running.')
    } finally {
      setIngesting(false)
    }
  }

  return (
    <div className="min-h-screen bg-surface-1">
      {/* Nav */}
      <header className="bg-white border-b border-gray-100 sticky top-0 z-10">
        <div className="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-xl">🔍</span>
            <span className="font-semibold text-gray-800">Job Market Intelligence</span>
          </div>
          <div className="flex items-center gap-4">
            {stats && (
              <div className="hidden md:flex items-center gap-6 text-sm text-gray-500">
                <span><b className="text-gray-800">{stats.total_jobs.toLocaleString()}</b> jobs indexed</span>
                <span><b className="text-gray-800">{stats.total_skills.toLocaleString()}</b> skills tracked</span>
                <span><b className="text-gray-800">{stats.total_companies.toLocaleString()}</b> companies</span>
              </div>
            )}
            <button
              onClick={handleIngest}
              disabled={ingesting}
              className="text-xs text-gray-500 border border-gray-200 rounded-lg px-3 py-1.5 hover:bg-gray-50 disabled:opacity-50"
            >
              {ingesting ? 'Ingesting…' : '⚡ Re-ingest data'}
            </button>
            {result && (
              <button
                onClick={() => setResult(null)}
                className="text-sm text-brand-600 hover:underline"
              >
                ← New analysis
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main */}
      <main className="max-w-5xl mx-auto px-4 py-10">
        {!result ? (
          <div className="space-y-8">
            <div className="text-center">
              <h1 className="text-3xl font-semibold text-gray-900 mb-3">
                What does the job market <em>actually</em> want right now?
              </h1>
              <p className="text-gray-500 max-w-xl mx-auto">
                Upload your resume and get a personalized gap analysis, company matches,
                and a learning plan — built from real job postings scraped this week.
              </p>
            </div>

            {stats && (
              <div className="grid grid-cols-3 gap-4 max-w-sm mx-auto">
                <StatCard label="Jobs indexed" value={stats.total_jobs} />
                <StatCard label="Skills tracked" value={stats.total_skills} />
                <StatCard label="Companies" value={stats.total_companies} />
              </div>
            )}

            {stats?.total_jobs === 0 && (
              <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 max-w-xl mx-auto text-center">
                <p className="text-sm text-amber-800 font-medium mb-2">Database is empty</p>
                <p className="text-sm text-amber-700 mb-3">
                  Click "⚡ Re-ingest data" in the header to scrape and index job postings first.
                  Takes about 5–10 minutes.
                </p>
              </div>
            )}

            <UploadZone onAnalyze={handleAnalyze} loading={loading} />

            {error && (
              <div className="bg-red-50 border border-red-200 rounded-xl p-4 max-w-xl mx-auto text-center">
                <p className="text-sm text-red-700">{error}</p>
              </div>
            )}
          </div>
        ) : (
          <ResultsDashboard result={result} />
        )}
      </main>
    </div>
  )
}
