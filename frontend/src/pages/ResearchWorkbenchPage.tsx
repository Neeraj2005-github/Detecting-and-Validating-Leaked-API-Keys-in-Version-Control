import { FormEvent, useEffect, useState } from 'react';
import { Activity, ArrowDownToLine, FlaskConical, GitBranch, ScanLine, ShieldCheck } from 'lucide-react';
import { statusDisplay } from '../utils/workbenchStatus';
import '../styles/workbench.css';

type Scan = { id: string; repository: string; status: string; completed_at: number; findings_count: number; reason?: string };
type Finding = { id: string; category: string; masked: string; current: boolean; historical: boolean; occurrence_count: number };
type Coverage = { current_scope: string; history_scope: string; commits_actually_scanned: number; limitations: string[]; outside_scope: string[] };
type ScanDetail = Scan & { coverage: Coverage | null; findings: Finding[]; detector: string };
type Decision = { validity: string; remediation: string; accepted: boolean; transition: string; evaluated_at: number; missing: string[];
  reasons: string[]; exposure: string; evidence_gaps: [string, string][]; policy_version: string };
type Evidence = { event_id: string; source: string; kind: string; value: string; observed: number; fresh: boolean;
  current: boolean; rejected: string | null; replacement?: string; replacement_owner?: string };
type Case = Finding & { scan: Scan; appearance_scan: string; repository: string; decision: Decision | null; evidence: Evidence[];
  audit_tail: string | null; latest_assessment_reason?: string; timeline: Decision[];
  occurrences: { commit: string; line: number; surface: string; path_locator: string }[] };
type RepositoryList = { repositories: string[]; scans: Scan[]; can_assess: boolean };
type Result = { candidate_validation: Record<string, number>; detection_validation: Record<string, Record<string, number>>;
  history_only_validation_eligible: number; formal_acceptance: string; lifecycle: Record<string, Record<string, Record<string, number>>> };

const API = (import.meta.env.VITE_WORKBENCH_URL || 'http://127.0.0.1:8000') + '/api/workbench';
const human = (value: string) => value.replace(/_/g, ' ');
const date = (value: number) => new Date(value * 1000).toLocaleString();
const pct = (value: number) => Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : 'Unavailable';

function Status({ state, accepted }: { state: string; accepted?: boolean }) {
  const [label, tone] = statusDisplay(state, accepted);
  return <span className={`sg-status sg-${tone}`}>{label}</span>;
}

export default function ResearchWorkbenchPage() {
  const [token, setToken] = useState('');
  const [session, setSession] = useState('');
  const [repositories, setRepositories] = useState<RepositoryList | null>(null);
  const [repository, setRepository] = useState('');
  const [includeHistory, setIncludeHistory] = useState(true);
  const [scan, setScan] = useState<ScanDetail | null>(null);
  const [finding, setFinding] = useState<Case | null>(null);
  const [section, setSection] = useState<'operations' | 'research'>('operations');
  const [research, setResearch] = useState<Result | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function api<T>(path: string, key = session, body?: object): Promise<T> {
    const response = await fetch(`${API}${path}`, { cache: 'no-store',
      headers: { Authorization: `Bearer ${key}`, ...(body ? { 'Content-Type': 'application/json' } : {}) },
      ...(body ? { method: 'POST', body: JSON.stringify(body) } : {}) });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const reason = typeof payload.detail === 'string' && /^[a-zA-Z_]+$/.test(payload.detail) ? payload.detail : 'request_failed';
      throw new Error(human(reason));
    }
    return response.json();
  }

  async function act(work: () => Promise<void>) {
    setError('');
    setBusy(true);
    try { await work(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Request failed'); }
    finally { setBusy(false); }
  }

  function connect(event: FormEvent) {
    event.preventDefault();
    void act(async () => {
      const list = await api<RepositoryList>('/repositories', token.trim());
      setSession(token.trim());
      setToken('');
      setRepositories(list);
      setRepository(list.repositories[0] ?? '');
    });
  }

  function selectScan(id: string) {
    setFinding(null);
    setScan(null);
    return act(async () => setScan(await api<ScanDetail>(`/scans/${id}`)));
  }

  function runScan(event: FormEvent) {
    event.preventDefault();
    setFinding(null);
    setScan(null);
    void act(async () => {
      const result = await api<Scan>(`/repositories/${repository}/scans`, session,
        { request_id: crypto.randomUUID(), history: includeHistory });
      setRepositories(await api<RepositoryList>('/repositories'));
      setScan(await api<ScanDetail>(`/scans/${result.id}`));
    });
  }

  function selectFinding(id: string) {
    setFinding(null);
    return act(async () => setFinding(await api<Case>(`/findings/${id}`)));
  }

  useEffect(() => {
    if (!finding?.id || !session || busy) return;
    let cancelled = false;
    const id = finding.id;
    const timer = window.setInterval(() => {
      void api<Case>(`/findings/${id}`).then(value => { if (!cancelled) setFinding(value); })
        .catch(() => { if (!cancelled) { setFinding(null); setError('Current decision unavailable. Reopen the finding to retry.'); } });
    }, 15000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [finding?.id, session, busy]);

  function assess() {
    if (!finding) return;
    const id = finding.id;
    setFinding(previous => previous && { ...previous, decision: null });
    void act(async () => setFinding(await api<Case>(`/findings/${id}/assessments`, session, { request_id: crypto.randomUUID() })));
  }

  function exportCase() {
    if (!finding) return;
    void act(async () => {
      const sanitized = await api<object>(`/findings/${finding.id}/export`);
      const href = URL.createObjectURL(new Blob([JSON.stringify(sanitized, null, 2)], { type: 'application/json' }));
      const anchor = document.createElement('a');
      anchor.href = href;
      anchor.download = 'secretguard-case.json';
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(href), 1000);
    });
  }

  const decision = finding?.decision;
  return <div className="sg-workbench">
    <header className="sg-header">
      <div className="sg-brand"><ShieldCheck size={26} /><div><strong>SecretGuard</strong><small>KL University · CYBER-137</small></div></div>
      {repositories && <nav aria-label="Workbench navigation">
        <button aria-current={section === 'operations' ? 'page' : undefined} onClick={() => setSection('operations')}><ScanLine size={17} /> Operations</button>
        <button aria-current={section === 'research' ? 'page' : undefined} onClick={() => { setSection('research'); void act(async () => setResearch(await api<Result>('/research'))); }}><FlaskConical size={17} /> Research</button>
        <button onClick={() => { setSession(''); setRepositories(null); setScan(null); setFinding(null); setResearch(null); setError(''); setSection('operations'); }}>Disconnect</button>
      </nav>}
    </header>
    <main className="sg-main">
      {error && <div className="sg-error" role="alert">{error}</div>}
      {!repositories && <section className="sg-panel sg-connect">
        <h1>Connect to the local workbench</h1>
        <p>Scan approved Git repositories and verify remediation using the isolated laboratory issuer.</p>
        <form onSubmit={connect}>
          <label htmlFor="sg-token">Workbench access token</label>
          <input id="sg-token" type="password" autoComplete="off" required value={token} onChange={event => setToken(event.target.value)} />
          <button className="sg-primary" disabled={busy}>Connect</button>
        </form>
      </section>}
      {repositories && section === 'operations' && <>
        <div className="sg-title"><div><h1>Repository operations</h1><p>Tracked source, reachable Git history, and evidence-based remediation.</p></div><span className="sg-lab"><Activity size={16} /> Isolated issuer</span></div>
        <section className="sg-panel">
          <form className="sg-scan-form" onSubmit={runScan}>
            <label>Authorized repository<select value={repository} onChange={event => setRepository(event.target.value)}>{repositories.repositories.map(alias => <option key={alias}>{alias}</option>)}</select></label>
            <label className="sg-checkbox"><input type="checkbox" checked={includeHistory} onChange={event => setIncludeHistory(event.target.checked)} /> Search reachable history</label>
            <button className="sg-primary" disabled={busy || !repository}><ScanLine size={17} /> Start scan</button>
          </form>
        </section>
        <div className="sg-grid">
          <section className="sg-panel"><h2><GitBranch size={18} /> Scan history</h2>
            {!repositories.scans.length && <p>No scans recorded.</p>}
            <div className="sg-scan-list">{repositories.scans.map(item => <button className="sg-scan-item" key={item.id} disabled={busy} aria-pressed={scan?.id === item.id} onClick={() => void selectScan(item.id)}>
              <span><strong>{item.repository}</strong><small>{date(item.completed_at)}</small></span><Status state={item.status} />
            </button>)}</div>
          </section>
          <section className="sg-panel"><h2>Coverage and findings</h2>
            {!scan && <p>Select a scan to inspect its coverage and masked findings.</p>}
            {scan && <><div className="sg-summary"><Status state={scan.status} /> <span>{scan.findings_count} findings</span>{scan.coverage && <span>{scan.coverage.commits_actually_scanned} commits searched</span>}</div>
              {scan.reason && <p role="status">{human(scan.reason)}</p>}
              {scan.coverage && <details open={scan.status === 'PARTIAL'}><summary>Scan scope and limitations</summary>
                <p>{scan.coverage.current_scope} · {scan.coverage.history_scope} · {scan.detector}</p>
                {scan.coverage.limitations.length > 0 && <p>{scan.coverage.limitations.map(human).join(', ')}</p>}
                <p>Outside scope: {scan.coverage.outside_scope.join(', ')}.</p>
              </details>}
              {scan.findings.length > 0 && <div className="sg-table-wrap"><table><thead><tr><th>Finding</th><th>Exposure</th><th>Occurrences</th></tr></thead><tbody>
                {scan.findings.map(item => <tr key={item.id}><td><button className="sg-text-button" disabled={busy} onClick={() => void selectFinding(item.id)} aria-label={`Open finding ${item.id.slice(0, 10)}`}>{human(item.category)} <code>{item.id.slice(0, 10)}</code></button><small>{item.masked}</small></td>
                  <td>{item.current ? (item.historical ? 'Current and history' : 'Current source') : 'History only'}</td><td>{item.occurrence_count}</td></tr>)}
              </tbody></table></div>}
            </>}
          </section>
        </div>
        {finding && <section className="sg-panel sg-case" aria-label="Finding details">
          <div className="sg-case-header"><div><h2>{human(finding.category)} <code>{finding.id.slice(0, 10)}</code></h2><p>{finding.repository} · {finding.masked}</p></div>
            <div className="sg-actions"><button disabled={busy} onClick={exportCase}><ArrowDownToLine size={16} /> Export audit</button><button className="sg-primary" disabled={busy || !repositories.can_assess} onClick={assess}>Assess and reconcile</button></div>
          </div>
          <div className="sg-case-states"><div><small>Exposure at assessment</small><strong>{decision?.exposure ? human(decision.exposure) : 'Pending'}</strong></div><div><small>Credential validity</small><Status state={decision?.validity ?? ''} /></div>
            <div><small>Remediation</small><Status state={decision?.remediation ?? ''} accepted={decision?.accepted} />{decision?.transition === 'REOPENED' && <Status state="REOPENED" />}</div></div>
          {finding.appearance_scan !== finding.scan.id && <p>Occurrences are from a previous scan. Latest repository coverage is <strong>{human(finding.scan.status)}</strong>.</p>}
          {decision && <><h3>Evidence checkpoints</h3><p>Policy {decision.policy_version} · Evaluated {date(decision.evaluated_at)}</p>
            <dl className="sg-gaps"><dt>Outstanding requirements</dt><dd>{decision.missing.length ? decision.missing.map(human).join(', ') : 'All applicable requirements met'}</dd>
              {finding.latest_assessment_reason && <><dt>Latest issuer response</dt><dd>{human(finding.latest_assessment_reason)}</dd></>}
              {decision.reasons.length > 0 && <><dt>Decision reasons</dt><dd>{decision.reasons.map(human).join(', ')}</dd></>}
              {decision.evidence_gaps.length > 0 && <><dt>Evidence gaps</dt><dd>{decision.evidence_gaps.map(([kind, reason]) => `${human(kind)} (${human(reason)})`).join(', ')}</dd></>}
            </dl></>}
          {finding.evidence.length > 0 && <details open><summary>Evidence received ({finding.evidence.length})</summary><div className="sg-table-wrap"><table><thead><tr><th>Checkpoint</th><th>Observation</th><th>Source</th><th>Evaluated trust</th><th>Observed</th></tr></thead><tbody>
            {finding.evidence.slice().sort((a, b) => b.observed - a.observed).map(event => <tr key={event.event_id}><td>{human(event.kind)}</td><td>{human(event.value)}{event.replacement && <small>Replacement {event.replacement.slice(0, 13)}</small>}</td><td>{human(event.source)}</td><td>{event.rejected ? human(event.rejected) : event.current ? 'Current and accepted as evidence' : event.fresh ? 'Superseded or unresolved' : 'Stale'}</td><td>{date(event.observed)}</td></tr>)}
          </tbody></table></div></details>}
          <details><summary>Exposure occurrences ({finding.occurrences.length})</summary><div className="sg-table-wrap"><table><thead><tr><th>Surface</th><th>Commit</th><th>Path locator</th><th>Line</th></tr></thead><tbody>
            {finding.occurrences.map(row => <tr key={`${row.surface}-${row.commit}-${row.path_locator}-${row.line}`}><td>{row.surface}</td><td><code>{row.commit.slice(0, 12)}</code></td><td><code>{row.path_locator.slice(0, 14)}</code></td><td>{row.line}</td></tr>)}
          </tbody></table></div></details>
          <details open><summary>Audit timeline ({finding.timeline.length})</summary>
            {finding.timeline.length === 0 ? <p>No lifecycle decisions recorded.</p> : <ol className="sg-timeline">{finding.timeline.map((step, i) => <li key={i}><strong>{human(step.transition)}</strong> <Status state={step.remediation} accepted={step.accepted} /> <small>{date(step.evaluated_at)}</small></li>)}</ol>}
            {finding.audit_tail && <p className="sg-anchor">Audit tail <code>{finding.audit_tail}</code></p>}
          </details>
        </section>}
      </>}
      {repositories && section === 'research' && <>
        <div className="sg-title"><div><h1>Registered research results</h1><p>Development experiments on versioned synthetic corpora.</p></div><span className="sg-status sg-warning">Independent evaluation pending</span></div>
        {research && <div className="sg-grid sg-research">
          <section className="sg-panel"><h2>Detection development</h2><dl className="sg-gaps">
            <dt>Random forest candidate recall</dt><dd>{pct(research.candidate_validation.recall)}</dd><dt>Precision</dt><dd>{pct(research.candidate_validation.precision)}</dd><dt>F1</dt><dd>{pct(research.candidate_validation.f1)}</dd>
            <dt>P1 eligible validation placements</dt><dd>{research.detection_validation.P1.tp} / {research.detection_validation.P1.tp + research.detection_validation.P1.fn}</dd>
            <dt>Frozen CP1 comparison</dt><dd>{research.detection_validation.B5.tp} / {research.detection_validation.B5.tp + research.detection_validation.B5.fn}</dd></dl>
            {research.history_only_validation_eligible === 0 && <p>History-only validation recall is undefined because the partition contains no eligible history-only positives.</p>}
          </section>
          <section className="sg-panel"><h2>Lifecycle development</h2><table><thead><tr><th>Partition</th><th>L3 unsafe closures</th><th>EGLR unsafe closures</th></tr></thead><tbody>
            {Object.entries(research.lifecycle).map(([partition, arms]) => <tr key={partition}><td>{partition} ({arms.L4.incomplete} incomplete)</td><td>{arms.L3.unsafe}</td><td>{arms.L4.unsafe}</td></tr>)}</tbody></table>
            <p>L3 and EGLR tied on frozen development validation. University acceptance remains {research.formal_acceptance}.</p>
          </section>
        </div>}
      </>}
    </main>
  </div>;
}
