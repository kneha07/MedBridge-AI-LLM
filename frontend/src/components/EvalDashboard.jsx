import { useEffect, useRef, useState } from 'react';
import Icon from './Icon';
import { apiFetch } from '../api';

// Evaluation tab: the numbers from backend/eval/dashboard.json (built by `python -m eval.summary` from the result files).
// Two series at most per chart; colors are the validated categorical slots 1 and 2 (blue, orange).
const S1 = '#2a78d6', S2 = '#eb6834';
const INK = '#18181b', INK2 = '#52525b', MUTED = '#71717a', GRID = '#e7e5e4';
const CONDITIONS = [['rag', 'With retrieval (the chatbot)'], ['plain', 'Plain LLM, no retrieval'], ['static', 'Hard-coded policy table']];

const pct = (x) => `${Math.round(x * 100)}%`;
const mean = (runs, k) => runs.reduce((a, r) => a + r[k], 0) / runs.length;
const runText = (runs, k, n) => `${runs.map(r => r[k]).join(' and ')} of ${n}${runs.length > 1 ? ` (${runs.length} runs)` : ''}`;

export default function EvalDashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    apiFetch('/api/eval/summary')
      .then(async r => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || 'Could not load the results.'); setData(d); })
      .catch(e => setError(e.message === 'Failed to fetch' ? 'The server could not be reached.' : e.message));
  }, []);

  if (error) return <Shell><div role="alert" className="ev-card" style={{ color: '#991b1b' }}>{error}</div></Shell>;
  if (!data) return <Shell><div className="ev-card" style={{ color: MUTED }}>Loading results…</div></Shell>;

  const first = data.chat.first, held = data.chat.heldout;
  const agentRuns = data.agent.scenarios.reduce((a, s) => a + s.runs, 0);
  const agentOk = data.agent.scenarios.reduce((a, s) => a + Math.round((s.success_rate || 0) * s.runs), 0);
  const cur = data.chunks.find(c => c.current);
  const line = data.chunks.filter(c => c.overlap === Math.round(c.size * 3 / 16)); // the overlap-proportional configs

  return (
    <Shell generated={data.generated_at} model={data.model}>
      <div className="ev-tiles">
        <Tile value={`${first.rag[0].correct}/${first.rag[0].n_answerable}`} label="chat answers correct with retrieval"
          note={`${first.plain[0].correct}/${first.plain[0].n_answerable} without it`} />
        <Tile value={held.rag.map(r => r.correct).join('–') + `/${held.rag[0].n_answerable}`} label="on held-out questions"
          note={`written before they were run; ${held.plain[0].correct}/${held.plain[0].n_answerable} without retrieval`} />
        <Tile value={`${agentOk}/${agentRuns}`} label="agent runs with the expected steps"
          note={`${data.agent.model}; ${data.agent.patients.length} patient${data.agent.patients.length > 1 ? 's' : ''}, both scenarios`} />
        <Tile value={pct(data.passage.passage[3])} label="answer passage in the top 5"
          note={`right document in the top 5: ${pct(data.passage.document[3])}`} />
      </div>

      <Card title="Chatbot: answerable questions correct" sub={`${data.model}. Bars show the share correct; a held-out bar with two runs shows their mean.`}>
        <Legend items={[[S1, `${first.label} (${first.rag[0].n_answerable} answerable)`], [S2, `${held.label} (${held.rag[0].n_answerable} answerable)`]]} />
        <ChatBars first={first} held={held} />
        <TableToggle>
          <table className="ev-table">
            <thead><tr><th>Condition</th><th>{first.label}: correct</th><th>{held.label}: correct</th><th>Unanswerable handled (first / held-out)</th><th>Cited a right source</th></tr></thead>
            <tbody>
              {CONDITIONS.map(([k, name]) => (
                <tr key={k}>
                  <td>{name}</td>
                  <td>{runText(first[k], 'correct', first[k][0].n_answerable)}</td>
                  <td>{runText(held[k], 'correct', held[k][0].n_answerable)}</td>
                  <td>{first[k][0].handled}/{first[k][0].n_unanswerable} · {held[k].map(r => r.handled).join(', ')}/{held[k][0].n_unanswerable}</td>
                  <td>{first[k][0].cited == null ? 'n/a' : `${first[k][0].cited}/${first[k][0].n_answerable}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableToggle>
        <p className="ev-note">The hard-coded table scores high on unanswerable questions mostly because it has little to answer from.</p>
      </Card>

      <div className="ev-two">
        <Card title="Right document vs. right passage" sub={`Share of ${data.passage.n} questions with a hit in the top k results (payer filter on).`}>
          <Legend items={[[S1, 'Right document'], [S2, 'Passage contains the answer']]} />
          <LineChart xs={data.passage.k.map(k => `k=${k}`)} series={[
            { name: 'Right document', color: S1, values: data.passage.document },
            { name: 'Passage contains the answer', color: S2, values: data.passage.passage },
          ]} fmt={pct} />
          <p className="ev-note">At k=1 the right document comes first {pct(data.passage.document[0])} of the time, but the chunk holding the answer only {pct(data.passage.passage[0])}.</p>
        </Card>
        <Card title="Chunk size: the two metrics disagree" sub={`MRR by chunk size in words (overlap about 19%). Current setting: ${cur.size} words.`}>
          <Legend items={[[S1, `Document MRR (${data.retrieval.n} queries)`], [S2, `Passage MRR@20 (${data.passage.n} questions)`]]} />
          <LineChart xs={line.map(c => `${c.size}`)} mark={line.findIndex(c => c.current)} series={[
            { name: 'Document MRR', color: S1, values: line.map(c => c.doc_mrr) },
            { name: 'Passage MRR@20', color: S2, values: line.map(c => c.passage_mrr) },
          ]} fmt={(v) => v.toFixed(2)} />
          <p className="ev-note">Larger chunks hold the answer more often but rank the right document lower, so the size stayed at {cur.size}.</p>
        </Card>
      </div>

      <div className="ev-two">
        <Card title="Retrieval with and without the payer filter" sub={`${data.retrieval.n} hand-written queries, document level.`}>
          <table className="ev-table">
            <thead><tr><th></th><th>Recall@1</th><th>Recall@3</th><th>Recall@5</th><th>MRR</th></tr></thead>
            <tbody>
              {[['Payer filter on', data.retrieval.filter_on], ['Payer filter off', data.retrieval.filter_off]].map(([n, r]) => (
                <tr key={n}><td>{n}</td>{['recall@1', 'recall@3', 'recall@5', 'mrr'].map(k => <td key={k} className="num">{r[k].toFixed(2)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="Agent: tool sequence" sub={`${data.agent.model}. ${data.agent.note}`}>
          {data.agent.scenarios.map(s => (
            <div key={s.name} className="ev-agent">
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
                <strong>{s.name}</strong>
                <span className="ev-pill" data-warn={s.success_rate < 1 || undefined}><Icon name={s.success_rate < 1 ? 'alert' : 'checkcircle'} size={13} /> {Math.round((s.success_rate || 0) * s.runs)}/{s.runs} runs as expected · {s.errors} errors</span>
              </div>
              <div className="ev-seq">{s.sequence.map((t, i) => <span key={i}>{t}</span>)}</div>
              {s.rate_limited > 0 && (
                <div className="ev-guard" style={{ color: '#92400e' }}>
                  {s.rate_limited} more run{s.rate_limited === 1 ? ' was' : 's were'} cut off by the API's rate limit and are not counted.
                </div>
              )}
              {s.guard && (
                <div className="ev-guard">
                  Guard: <strong>{s.guard.refused_calls}</strong> out-of-order call{s.guard.refused_calls === 1 ? '' : 's'} refused · <strong>{s.guard.nudges}</strong> nudge{s.guard.nudges === 1 ? '' : 's'} · <strong>{s.guard.runs_ending_incomplete}</strong> run{s.guard.runs_ending_incomplete === 1 ? '' : 's'} left incomplete
                </div>
              )}
              {Object.keys(s.by_patient || {}).length > 1 && (
                <table className="ev-table ev-mini">
                  <thead><tr><th>Patient</th><th>As expected</th><th>Record found</th></tr></thead>
                  <tbody>{Object.entries(s.by_patient).map(([p, v]) => (
                    <tr key={p}><td>{p}</td>{v.runs
                      ? <><td className="num">{v.ok}/{v.runs}</td><td className="num">{v.patient_found}/{v.runs}</td></>
                      : <td colSpan={2} style={{ color: '#71717a' }}>not run (rate limit)</td>}</tr>
                  ))}</tbody>
                </table>
              )}
            </div>
          ))}
          {data.agent.appeal_cited.length > 0 && <p className="ev-note">Appeals cited {data.agent.appeal_cited.join(', ')}.</p>}
        </Card>
      </div>

      {data.similar_cases && <SimilarCasesCard r={data.similar_cases} />}

      <details className="ev-card ev-caveats">
        <summary>How to read these numbers, and where they come from</summary>
        <ul>
          <li>The question sets are small and were written by the author after reading the policies. Treat them as a sanity check, not a benchmark.</li>
          <li>Chat answers are scored by pattern matching against expected facts, which is coarse; misses are listed in the README.</li>
          <li>Differences of one or two questions are within run-to-run variation (the two held-out runs differ by one).</li>
          <li>Payer decisions in the agent runs are simulated.</li>
        </ul>
        <div style={{ fontSize: 13, color: MUTED, marginTop: 8 }}>Source files (in backend/):</div>
        <ul className="ev-sources">{data.sources.map(s => <li key={s.file}><code>{s.file}</code> <span>{s.date}</span></li>)}</ul>
      </details>
    </Shell>
  );
}

function SimilarCasesCard({ r }) {
  const rel = r.relevance_top5;
  const pairs = [['Same treatment', rel.same_treatment, rel.random_same_treatment], ['Same diagnosis', rel.same_diagnosis, rel.random_same_diagnosis]];
  const auc = r.outcome.auc;
  const signal = auc >= 0.6 ? 'some' : auc > 0.55 ? 'weak' : 'almost no';
  return (
    <Card title="Similar real reviews: are they similar, and do outcomes repeat?"
      sub={`${r.queries} California reviews from ${r.held_out_from_year} on, each searched only against earlier years, using the case description without the reviewer's reasoning.`}>
      <div className="ev-two" style={{ gap: 20 }}>
        <div>
          <Legend items={[[S1, '5 nearest reviews'], [S2, '5 random reviews, same treatment type']]} />
          {pairs.map(([label, near, rand]) => (
            <div key={label} className="ev-pair">
              <div className="ev-pair-label">{label} as the query</div>
              {[[near, S1, 'nearest'], [rand, S2, 'random']].map(([v, c, n]) => (
                <div key={n} className="ev-pair-row" title={`${n}: ${pct(v)}`}>
                  <i style={{ width: `${v * 100}%`, background: c }} /><span>{pct(v)}</span>
                </div>
              ))}
            </div>
          ))}
        </div>
        <div>
          <div className="ev-tile-value" style={{ fontSize: 28 }}>AUC {auc.toFixed(2)}</div>
          <p className="ev-note" style={{ marginTop: 4 }}>
            Using the share of the {r.neighbors} nearest that overruled the plan to tell whether a review overruled it: 0.5 is chance, so the outcomes of similar cases carry {signal} signal. Base rate: {pct(r.outcome.base_rate_overruled)} overruled.
          </p>
          <table className="ev-table ev-mini">
            <thead><tr><th>Nearest overruled</th><th>Reviews</th><th>Actually overruled</th></tr></thead>
            <tbody>{r.outcome.bands.map(b => (
              <tr key={b.neighbors_overruled}><td>{b.neighbors_overruled}</td><td className="num">{b.cases}</td><td className="num">{b.actually_overruled == null ? '—' : pct(b.actually_overruled)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </div>
      <p className="ev-note">
        By treatment type: {Object.entries(r.by_group).filter(([, v]) => v.auc != null).map(([g, v]) =>
          `${g} ${v.auc.toFixed(2)} (${v.queries} reviews${v.queries < 30 ? ', too few to judge' : ''})`).join(' · ')}.
        In {r.held_out_from_year}–2026, {pct(r.outcome.base_rate_overruled)} of reviews overruled the plan, more than in earlier years.
        The case description is cut before the reviewer's reasoning but may still hint at the outcome, so this AUC may be somewhat optimistic.
        The panel on the review screen shows these cases as context for the reviewer, not as a prediction.
      </p>
    </Card>
  );
}

function Shell({ children, generated, model }) {
  return (
    <div className="ev-root">
      <h2 className="serif" style={{ fontSize: 30, fontWeight: 800, letterSpacing: '-0.8px', color: INK, margin: '0 0 4px' }}>Evaluation</h2>
      <p style={{ color: MUTED, fontSize: 14.5, margin: '0 0 22px' }}>
        How well retrieval, the chatbot and the agent do on the project's test questions.{generated ? ` Summary built ${generated}${model ? `; LLM results from ${model}` : ''}.` : ''}
      </p>
      {children}
    </div>
  );
}

function Tile({ value, label, note }) {
  return (
    <div className="ev-tile">
      <div className="ev-tile-value">{value}</div>
      <div className="ev-tile-label">{label}</div>
      <div className="ev-tile-note">{note}</div>
    </div>
  );
}

function Card({ title, sub, children }) {
  return (
    <section className="ev-card" aria-label={title}>
      <h3>{title}</h3>
      {sub && <p className="ev-sub">{sub}</p>}
      {children}
    </section>
  );
}

function Legend({ items }) {
  return (
    <div className="ev-legend">
      {items.map(([c, t]) => <span key={t}><i style={{ background: c }} />{t}</span>)}
    </div>
  );
}

function TableToggle({ children }) {
  return <details className="ev-tabletoggle"><summary>Show as a table</summary>{children}</details>;
}

function useWidth(min = 280) {
  const ref = useRef(null);
  const [w, setW] = useState(560);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(min, e.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, [min]);
  return [ref, w];
}

function Tooltip({ tip }) {
  if (!tip) return null;
  return (
    <div role="tooltip" className="ev-tip" style={{ left: tip.x, top: tip.y }}>
      {tip.title && <div className="ev-tip-title">{tip.title}</div>}
      {tip.rows.map(([c, name, v]) => (
        <div key={name} className="ev-tip-row"><i style={{ background: c }} /><span>{name}</span><strong>{v}</strong></div>
      ))}
    </div>
  );
}

function ChatBars({ first, held }) {
  const [ref, w] = useWidth();
  const [tip, setTip] = useState(null);
  const narrow = w < 520;  // on phones each label sits above its bars instead of beside them
  const left = narrow ? 2 : 190, right = 84, bar = 14, gap = 2, rowGap = 20, labelH = narrow ? 20 : 0;
  const plot = w - left - right;
  const rowH = bar * 2 + gap;
  const H = CONDITIONS.length * (rowH + rowGap + labelH) + 18;
  const show = (e, title, rows) => {
    const r = e.currentTarget.ownerSVGElement.parentElement.getBoundingClientRect();
    setTip({ x: Math.min(e.clientX - r.left + 12, w - 230), y: e.clientY - r.top + 12, title, rows });
  };
  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <svg width={w} height={H} role="img" aria-label="Answerable questions correct, by condition and question set">
        {[0, 0.5, 1].map(t => (
          <g key={t}>
            <line x1={left + t * plot} x2={left + t * plot} y1={0} y2={H - 18} stroke={GRID} />
            <text x={left + t * plot} y={H - 4} fontSize="11" fill={MUTED} textAnchor={t === 0 && narrow ? 'start' : 'middle'}>{pct(t)}</text>
          </g>
        ))}
        {CONDITIONS.map(([k, name], i) => {
          const y0 = i * (rowH + rowGap + labelH) + 6 + labelH;
          const sets = [[first, S1, first.label], [held, S2, held.label]];
          return (
            <g key={k}>
              {narrow
                ? <text x={left} y={y0 - 7} fontSize="12.5" fontWeight="600" fill={INK}>{name}</text>
                : <text x={left - 10} y={y0 + rowH / 2 + 4} fontSize="13" fontWeight="600" fill={INK} textAnchor="end">{name}</text>}
              {sets.map(([set, color, label], j) => {
                const runs = set[k], n = runs[0].n_answerable, v = mean(runs, 'correct') / n;
                const y = y0 + j * (bar + gap), bw = Math.max(2, v * plot);
                return (
                  <g key={label} onMouseMove={(e) => show(e, name, [[color, label, runText(runs, 'correct', n)]])} onMouseLeave={() => setTip(null)}>
                    <rect x={left} y={y - 3} width={plot + right} height={bar + 6} fill="transparent" />
                    <path d={`M${left} ${y} h${bw - 4} a4 4 0 0 1 4 4 v${bar - 8} a4 4 0 0 1 -4 4 h${-(bw - 4)} z`} fill={color} />
                    <text x={left + bw + 6} y={y + bar - 3} fontSize="12" fill={INK2} style={{ fontVariantNumeric: 'tabular-nums' }}>
                      {runs.map(r => r.correct).join(', ')}/{n}
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      <Tooltip tip={tip} />
    </div>
  );
}

function LineChart({ xs, series, fmt, mark = -1 }) {
  const [ref, w] = useWidth(260);
  const [hover, setHover] = useState(null);
  const left = 36, right = 14, top = 12, H = 210, bottom = 26;
  const plotW = w - left - right, plotH = H - top - bottom;
  const x = (i) => left + (xs.length === 1 ? plotW / 2 : (i / (xs.length - 1)) * plotW);
  const y = (v) => top + (1 - v) * plotH;
  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    let best = 0;
    xs.forEach((_, i) => { if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i; });
    setHover({ i: best, py: e.clientY - r.top });
  };
  const tip = hover && {
    x: Math.min(x(hover.i) + 12, w - 220), y: Math.max(0, hover.py - 10), title: xs[hover.i] + (hover.i === mark ? ' (current)' : ''),
    rows: series.map(s => [s.color, s.name, fmt(s.values[hover.i])]),
  };
  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <svg width={w} height={H} role="img" aria-label={series.map(s => `${s.name}: ${s.values.map(fmt).join(', ')}`).join('; ')}
        onMouseMove={move} onMouseLeave={() => setHover(null)}>
        {[0, 0.25, 0.5, 0.75, 1].map(t => (
          <g key={t}>
            <line x1={left} x2={w - right} y1={y(t)} y2={y(t)} stroke={GRID} strokeDasharray={t === 0 ? undefined : '2 4'} />
            <text x={left - 8} y={y(t) + 4} fontSize="11" fill={MUTED} textAnchor="end">{t === 0 ? '0' : t.toFixed(2).replace(/0$/, '')}</text>
          </g>
        ))}
        {xs.map((t, i) => (
          <text key={t} x={x(i)} y={H - 8} fontSize="11.5" fill={i === mark ? INK : MUTED} fontWeight={i === mark ? 700 : 400} textAnchor="middle">{t}</text>
        ))}
        {mark >= 0 && <line x1={x(mark)} x2={x(mark)} y1={top} y2={top + plotH} stroke="#a1a1aa" strokeDasharray="3 3" />}
        {hover && <line x1={x(hover.i)} x2={x(hover.i)} y1={top} y2={top + plotH} stroke={INK2} strokeWidth="1" />}
        {series.map(s => (
          <g key={s.name}>
            <polyline points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(' ')} fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            {s.values.map((v, i) => (
              <circle key={i} cx={x(i)} cy={y(v)} r={hover?.i === i ? 5 : 4} fill={s.color} stroke="white" strokeWidth="2" />
            ))}
          </g>
        ))}
      </svg>
      <Tooltip tip={tip} />
    </div>
  );
}
