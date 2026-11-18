import { Fragment, useEffect, useState } from 'react';
import Icon from './Icon';
import { apiFetch } from '../api';

// Real California independent medical reviews closest to this request (backend imr_cases.py). Outcomes are
// states, so they wear status colors with a label and icon; they describe past decisions, not a prediction.
const OUT = {
  overturned: { label: 'Plan overruled', short: 'Overruled', color: '#16a34a', bg: '#dcfce7', fg: '#166534', icon: 'checkcircle' },
  'partly overturned': { label: 'Overruled in part', short: 'In part', color: '#d97706', bg: '#fef3c7', fg: '#92400e', icon: 'alert' },
  upheld: { label: 'Denial upheld', short: 'Upheld', color: '#a1a1aa', bg: '#f4f4f5', fg: '#3f3f46', icon: 'x' },
};
const ORDER = ['overturned', 'partly overturned', 'upheld'];
// Words reviewers use when they weigh the documentation; highlighted so the reason stands out.
const KEY = /\b(\d+|four|six|eight|twelve)\s*(?:to\s*(?:\d+|six|eight)\s*)?weeks?\b|conservative|physical therapy|documentation|documented|red flags?|neurologic\w*|radiculopathy|failed|despite/gi;

function Marked({ text }) {
  const parts = [];
  let last = 0;
  for (const m of text.matchAll(KEY)) {
    parts.push(text.slice(last, m.index), <mark key={m.index}>{m[0]}</mark>);
    last = m.index + m[0].length;
  }
  parts.push(text.slice(last));
  return <>{parts.map((p, i) => <Fragment key={i}>{p}</Fragment>)}</>;
}

export default function SimilarCases({ treatmentType, description, diagnosis }) {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    let live = true;
    apiFetch('/api/similar-cases', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ treatment_type: treatmentType || '', treatment_description: description || '', diagnosis: diagnosis || '' }),
    })
      .then(async r => { const d = await r.json(); if (!r.ok) throw new Error(d.detail || 'Unavailable'); if (live) setState({ status: 'done', ...d }); })
      .catch(e => live && setState({ status: 'error', error: e.message }));
    return () => { live = false; };
  }, [treatmentType, description, diagnosis]);

  if (state.status === 'loading') return <div className="sc-panel sc-muted"><Icon name="search" size={16} /> Finding similar real reviews…</div>;
  if (state.status === 'error') return <div className="sc-panel sc-muted"><Icon name="search" size={16} /> Similar real reviews are not available: {state.error}</div>;

  const { neighbors, outcomes, group_outcomes: base, cases, source, group } = state;
  const won = outcomes.overturned + outcomes['partly overturned'];
  const baseN = ORDER.reduce((a, o) => a + (base[o] || 0), 0);
  const baseWon = baseN ? ((base.overturned || 0) + (base['partly overturned'] || 0)) / baseN : null;

  return (
    <section className="sc-panel" aria-label="Similar real reviews">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap' }}>
        <strong style={{ fontSize: 16, color: '#18181b' }}>Similar real reviews</strong>
        <span style={{ fontSize: 13, color: '#71717a' }}>California independent medical reviews of {group === 'all treatments' ? 'any treatment' : `${group} requests`}, closest to this one</span>
      </div>

      <p style={{ margin: '8px 0 6px', fontSize: 14.5, color: '#27272a', lineHeight: 1.5 }}>
        In the <strong>{neighbors}</strong> most similar cases, an independent reviewer overruled the plan's denial in <strong>{won}</strong>
        {outcomes['partly overturned'] ? ` (${outcomes['partly overturned']} in part)` : ''} and upheld it in <strong>{outcomes.upheld}</strong>.
        {baseWon != null && <> Across all {baseN.toLocaleString()} {group === 'all treatments' ? '' : `${group} `}reviews: {Math.round(baseWon * 100)}% overruled.</>}
      </p>
      <div className="sc-bar" role="img" aria-label={ORDER.map(o => `${OUT[o].label}: ${outcomes[o]}`).join(', ')}>
        {ORDER.filter(o => outcomes[o]).map(o => (
          <i key={o} style={{ flex: outcomes[o], background: OUT[o].color }} title={`${OUT[o].label}: ${outcomes[o]} of ${neighbors}`} />
        ))}
        {baseWon != null && <b style={{ left: `${baseWon * 100}%` }} title={`All ${group} reviews: ${Math.round(baseWon * 100)}% overruled`} />}
      </div>
      <div className="sc-legend">
        {ORDER.map(o => <span key={o}><i style={{ background: OUT[o].color }} />{OUT[o].label} {outcomes[o]}</span>)}
        {baseWon != null && <span><b />all {group === 'all treatments' ? '' : group} reviews</span>}
      </div>

      <ol className="sc-cases">
        {cases.map(c => {
          const o = OUT[c.outcome] || OUT.upheld;
          return (
            <li key={c.id}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <span className="sc-badge" style={{ background: o.bg, color: o.fg }}><Icon name={o.icon} size={13} />{o.short}</span>
                <span style={{ fontSize: 13.5, fontWeight: 700, color: '#18181b' }}>{c.diagnosis}</span>
                <span style={{ fontSize: 12.5, color: '#71717a' }}>{c.treatment} · {c.year} · {c.age}{c.gender ? `, ${c.gender.toLowerCase()}` : ''}</span>
                <span style={{ marginLeft: 'auto', fontSize: 12, color: '#71717a', fontVariantNumeric: 'tabular-nums' }} title="Cosine similarity of the case summary to this request">{Math.round(c.similarity * 100)}% similar</span>
              </div>
              <blockquote>
                <Marked text={c.reason || c.deciding} />
                {c.reason && <span className="sc-conclusion"> {c.deciding}</span>}
              </blockquote>
              <details>
                <summary>Reviewer's full summary · {c.id}</summary>
                <p><Marked text={c.summary} /></p>
                {c.result && <p style={{ color: '#52525b' }}><strong>Final result:</strong> {c.result}</p>}
              </details>
            </li>
          );
        })}
      </ol>
      <div style={{ fontSize: 12.5, color: '#71717a', marginTop: 8, lineHeight: 1.5 }}>
        Past decisions, not a prediction for this request; California plans only. Source: <a href={source.url} target="_blank" rel="noreferrer">{source.name}</a> ({source.license}).
      </div>
    </section>
  );
}
