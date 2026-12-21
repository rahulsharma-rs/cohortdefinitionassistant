import React, { useState } from 'react';
import { downloadCohortPdf } from '../services/api';

/**
 * RefinedCohortDisplay — card-based display of the final refined cohort.
 */
export default function RefinedCohortDisplay({ result }) {
  const [isExporting, setIsExporting] = useState(false);
  const [exportError, setExportError] = useState('');

  if (!result) return null;

  const definition = result.refined_definition || {};
  const verification = result.verification_status || {};
  const terminology = result.terminology_mappings || {};

  async function exportPdf() {
    setIsExporting(true);
    setExportError('');
    try {
      await downloadCohortPdf(result);
    } catch (error) {
      setExportError(error.message || 'CORA could not export the PDF. Please try again.');
    } finally {
      setIsExporting(false);
    }
  }

  // Build a refined cohort definition paragraph if one isn't provided
  const buildCohortParagraph = () => {
    if (definition.human_readable_summary) return definition.human_readable_summary;
    const parts = [];
    if (definition.study_objective) {
      parts.push(definition.study_objective);
    }
    const inc = definition.inclusion_criteria || [];
    if (inc.length > 0) {
      const criteria = inc.map(c => (typeof c === 'string' ? c : c.description)).filter(Boolean);
      if (criteria.length > 0) {
        parts.push(`Inclusion criteria: ${criteria.join('; ')}.`);
      }
    }
    const exc = definition.exclusion_criteria || [];
    if (exc.length > 0) {
      const criteria = exc.map(c => (typeof c === 'string' ? c : c.description)).filter(Boolean);
      if (criteria.length > 0) {
        parts.push(`Exclusion criteria: ${criteria.join('; ')}.`);
      }
    }
    if (definition.index_event?.description) {
      parts.push(`Index event: ${definition.index_event.description}.`);
    }
    if (definition.baseline_window?.days_before_index) {
      parts.push(`Baseline window: ${definition.baseline_window.days_before_index} days before index.`);
    }
    if (definition.followup_window?.days_after_index) {
      parts.push(`Follow-up window: ${definition.followup_window.days_after_index} days after index.`);
    }
    return parts.join(' ') || null;
  };

  const cohortParagraph = buildCohortParagraph();

  return (
    <div className="card refined-cohort" id="refined-cohort-display">
      <div className="card__header refined-cohort__header">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="var(--color-success)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline points="22 4 12 14.01 9 11.01" />
        </svg>
        <div>
          <div className="card__title">Refined Cohort Definition</div>
          <div className="card__subtitle">
            {verification.overall_status && (
              <VerificationBadge status={verification.overall_status} />
            )}
          </div>
        </div>
        <button
          type="button"
          className="btn btn--secondary btn--small refined-cohort__export"
          onClick={exportPdf}
          disabled={isExporting}
        >
          {isExporting ? 'Exporting PDF…' : 'Export PDF'}
        </button>
      </div>
      {exportError && <p className="refined-cohort__export-error" role="alert">{exportError}</p>}

      {/* Refined Cohort Definition Paragraph — synthesized summary */}
      {cohortParagraph && (
        <Section title="Cohort Definition">
          <div className="refined-cohort__objective" style={{ 
            background: 'linear-gradient(135deg, var(--color-primary-light), var(--color-surface))', 
            borderLeft: '4px solid var(--color-primary)', 
            fontSize: '0.93rem',
            lineHeight: '1.7'
          }}>
            {cohortParagraph}
          </div>
        </Section>
      )}
    
      {/* Study Objective */}
      {definition.study_objective && (
        <Section title="Study Objective">
          <div className="refined-cohort__objective">{definition.study_objective}</div>
        </Section>
      )}

      {/* Inclusion Criteria */}
      {definition.inclusion_criteria?.length > 0 && (
        <Section title="Inclusion Criteria">
          <CriteriaList criteria={definition.inclusion_criteria} />
        </Section>
      )}

      {/* Exclusion Criteria */}
      {definition.exclusion_criteria?.length > 0 && (
        <Section title="Exclusion Criteria">
          <CriteriaList criteria={definition.exclusion_criteria} />
        </Section>
      )}

      {/* Index Event */}
      {definition.index_event && (
        <Section title="Index Event">
          <div className="refined-cohort__objective">
            {definition.index_event.description}
            {definition.index_event.domain && (
              <span style={{ color: 'var(--color-text-secondary)', fontSize: '0.85rem' }}>
                {' '} — Domain: {definition.index_event.domain}
              </span>
            )}
          </div>
        </Section>
      )}

      {/* Temporal Logic */}
      {definition.temporal_logic?.length > 0 && (
        <Section title="Temporal Logic">
          <ul className="criteria-list">
            {definition.temporal_logic.map((rule, i) => (
              <li key={i} className="criterion">
                <span className="criterion__id">T{i + 1}</span>
                <div>
                  <div className="criterion__text">{rule.rule}</div>
                  {rule.criteria_ids?.length > 0 && (
                    <div className="criterion__temporal">
                      Applies to: {rule.criteria_ids.join(', ')}
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {/* Windows */}
      {(definition.baseline_window || definition.followup_window) && (
        <Section title="Observation Windows">
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
            {definition.baseline_window && (
              <div style={{
                background: 'var(--color-info-bg)',
                padding: '12px',
                borderRadius: 'var(--radius-md)',
                fontSize: '0.875rem',
              }}>
                <div style={{ fontWeight: 600, color: 'var(--color-info)', marginBottom: '4px' }}>
                  Baseline Window
                </div>
                <div>{definition.baseline_window.days_before_index} days before index</div>
                {definition.baseline_window.description && (
                  <div style={{ color: 'var(--color-text-secondary)', fontSize: '0.8rem', marginTop: '4px' }}>
                    {definition.baseline_window.description}
                  </div>
                )}
              </div>
            )}
            {definition.followup_window && (
              <div style={{
                background: 'var(--color-success-bg)',
                padding: '12px',
                borderRadius: 'var(--radius-md)',
                fontSize: '0.875rem',
              }}>
                <div style={{ fontWeight: 600, color: 'var(--color-success)', marginBottom: '4px' }}>
                  Follow-up Window
                </div>
                <div>{definition.followup_window.days_after_index} days after index</div>
                {definition.followup_window.description && (
                  <div style={{ color: 'var(--color-text-secondary)', fontSize: '0.8rem', marginTop: '4px' }}>
                    {definition.followup_window.description}
                  </div>
                )}
              </div>
            )}
          </div>
        </Section>
      )}

      {/* Terminology Mappings */}
      {terminology.terminology_mappings?.length > 0 && (
        <Section title="Terminology Mappings">
          <div style={{ overflowX: 'auto' }}>
            <table className="terminology-table">
              <thead>
                <tr>
                  <th scope="col">Criterion</th>
                  <th scope="col">Concept</th>
                  <th scope="col">Standard code</th>
                  <th scope="col">Vocabulary</th>
                  <th scope="col">i2b2 mapping</th>
                  <th scope="col">ICD source codes</th>
                  <th scope="col">Patients</th>
                </tr>
              </thead>
              <tbody>
                {terminology.terminology_mappings
                  .filter((m) => m.mapped_concepts?.length > 0)
                  .map((mapping) => (
                    mapping.mapped_concepts.map((concept, j) => (
                      <tr key={`${mapping.criterion_id}-${concept.concept_id}`}>
                        {j === 0 && (
                          <td rowSpan={mapping.mapped_concepts.length} style={{ fontWeight: 500 }}>
                            {mapping.criterion_id}
                          </td>
                        )}
                        <td>
                          {concept.concept_name}
                          {concept.match_type === 'reviewed' && <div className="card__subtitle">Approved in review</div>}
                        </td>
                        <td style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>
                          {concept.concept_code}
                        </td>
                        <td>{concept.vocabulary_id}</td>
                        <td><I2b2Mapping mapping={concept.i2b2_mapping} /></td>
                        <td>
                          <IcdSourceCodes
                            icd10cm={concept.icd10cm_source_codes}
                            icd9cm={concept.icd9cm_source_codes}
                          />
                        </td>
                        <td>{concept.patient_count?.toLocaleString() || '—'}</td>
                      </tr>
                    ))
                  ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {/* Verification Results */}
      {verification.criteria_verification?.length > 0 && (
        <Section title="Verification Results">
          {verification.criteria_verification.map((crit, i) => (
            <div key={i} style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: '8px',
              margin: '8px 0',
              padding: '8px 12px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--color-bg)',
            }}>
              <VerificationBadge status={crit.status} />
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 500, fontSize: '0.875rem' }}>
                  {crit.criterion_id}: {crit.criterion_description}
                </div>
                {crit.issues?.length > 0 && (
                  <div style={{ fontSize: '0.8rem', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
                    {crit.issues.join(' ')}
                  </div>
                )}
                {crit.suggestions?.length > 0 && (
                  <div style={{ fontSize: '0.8rem', color: 'var(--color-info)', marginTop: '2px' }}>
                    💡 {crit.suggestions.join('; ')}
                  </div>
                )}
              </div>
            </div>
          ))}
          {verification.summary && (
            <div style={{
              marginTop: '12px',
              padding: '12px',
              borderRadius: 'var(--radius-md)',
              background: 'var(--color-info-bg)',
              fontSize: '0.875rem',
              color: 'var(--color-text-primary)',
            }}>
              <strong>Summary:</strong> {verification.summary}
            </div>
          )}
        </Section>
      )}
    </div>
  );
}

function I2b2Mapping({ mapping }) {
  if (!mapping || mapping.status === 'unavailable') return <span>Ontology unavailable</span>;
  if (mapping.matches.length === 0) return <span>No coded match</span>;

  const { matches } = mapping;
  const sourceMatch = mapping.status === 'source_code';
  return (
    <div className="i2b2-mapping">
      <span className="i2b2-mapping__name">{matches[0].name}</span>
      <span className="i2b2-mapping__type">{sourceMatch ? 'Via recorded ICD source code' : 'Exact vocabulary code'}</span>
      <details>
        <summary>{matches.length === 1 ? 'Show i2b2 path' : `Show ${matches.length} i2b2 paths`}</summary>
        <ul className="i2b2-mapping__paths">
          {matches.map((match) => (
            <li key={`${match.vocabulary}-${match.code}-${match.path}`}>
              <span>{match.name}</span>
              <code>{match.vocabulary} {match.code}</code>
              <code className="i2b2-mapping__path">{match.path}</code>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function IcdSourceCodes({ icd10cm = [], icd9cm = [] }) {
  const hasIcd10 = icd10cm.length > 0;
  const codes = hasIcd10 ? icd10cm : icd9cm;
  if (codes.length === 0) return <span aria-label="No ICD source codes in the catalog">—</span>;
  const visible = codes.slice(0, 3);
  const remaining = codes.slice(3);
  return (
    <div className="icd-source-codes">
      <span className="icd-source-codes__vocabulary">{hasIcd10 ? 'ICD-10-CM' : 'ICD-9-CM fallback'}</span>
      <ul className="icd-source-codes__list">
        {visible.map((code) => <li key={code}><code>{code}</code></li>)}
      </ul>
      {remaining.length > 0 && (
        <details>
          <summary>Show {remaining.length.toLocaleString()} more</summary>
          <ul className="icd-source-codes__list">
            {remaining.map((code) => <li key={code}><code>{code}</code></li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

/* ── Helper Components ──────────────────────────────────────────── */

function Section({ title, children }) {
  return (
    <div className="refined-cohort__section">
      <div className="refined-cohort__section-title">{title}</div>
      {children}
    </div>
  );
}

function CriteriaList({ criteria }) {
  return (
    <ul className="criteria-list">
      {criteria.map((crit, i) => (
        <li key={i} className={`criterion ${crit.revised ? 'criterion--revised' : ''}`}>
          <span className="criterion__id">{crit.id}</span>
          <div>
            <div className="criterion__text">{crit.description}</div>
            {crit.temporal && (
              <div className="criterion__temporal">⏱ {crit.temporal}</div>
            )}
            {crit.revision_note && (
              <div className="criterion__revision-note">📝 {crit.revision_note}</div>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

function VerificationBadge({ status }) {
  const normalized = (status || '').toUpperCase().replace(/ /g, '_');
  let className = 'verification-badge--supported';
  let label = status;

  if (normalized.includes('NOT_SUPPORTED')) {
    className = 'verification-badge--unsupported';
    label = 'Not Supported';
  } else if (normalized.includes('PARTIAL') || normalized.includes('NEEDS_MODIFICATION')) {
    className = 'verification-badge--partial';
    label = normalized.includes('PARTIAL') ? 'Partially Supported' : 'Needs Modification';
  } else {
    label = 'Supported';
  }

  return <span className={`verification-badge ${className}`}>{label}</span>;
}
