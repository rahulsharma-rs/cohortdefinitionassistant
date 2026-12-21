import React, { useEffect, useRef, useState } from 'react';
import { getReviewChanges } from './reviewChanges';

const STAGES = {
  inference: {
    title: 'Is this what you meant?',
    intro: 'Here’s how I understood your cohort definition.',
    approval: 'Approve and plan criteria',
    example: 'For example, include adults 21 and older.',
  },
  expansion: {
    title: 'Review the criteria and sources',
    intro: 'Here’s what I plan to check and where I’ll look in the catalog.',
    approval: 'Approve and draft cohort',
    example: 'For example, use visit records to check follow-up.',
  },
  drafting: {
    title: 'Review the first draft',
    intro: 'Here’s my starting definition. Check who qualifies, who is excluded, and what timing rules apply.',
    approval: 'Approve and start refinement',
    example: 'For example, require follow-up within six months of the first prescription.',
  },
};

const FIELD_LABELS = {
  target_population: 'Who the study is about',
  index_event: 'Event that starts the timeline',
  inclusion: 'Include',
  exclusion: 'Exclude',
  inclusion_criteria: 'Who to include',
  exclusion_criteria: 'Who to exclude',
  temporal: 'Timing',
  temporal_windows: 'Time windows',
  temporal_logic: 'Timing rules',
  criteria_ids: 'Applies to',
  id: 'Rule ID',
  targeted_csvs: 'Catalog sources',
  csv_id: 'Catalog file',
  catalog_terms: 'Catalog search terms',
  review_message: 'CORA’s explanation',
  human_readable_summary: 'Draft summary',
  followup_window: 'Follow-up window',
  days_after_index: 'Days after the start event',
  days_before_index: 'Days before the start event',
};

function fieldLabel(key) {
  if (FIELD_LABELS[key]) return FIELD_LABELS[key];
  const words = key.replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function hasValue(value) {
  if (value == null || value === '') return false;
  if (typeof value === 'object') return Object.values(value).some(hasValue);
  return true;
}

function ReviewValue({ value }) {
  if (Array.isArray(value)) {
    return (
      <ul className="cohort-review__list">
        {value.filter(hasValue).map((item, index) => <li key={index}><ReviewValue value={item} /></li>)}
      </ul>
    );
  }
  if (typeof value === 'object' && value !== null) return <ReviewFields fields={value} />;
  return <span>{typeof value === 'boolean' ? (value ? 'Yes' : 'No') : value}</span>;
}

function ReviewFields({ fields }) {
  return (
    <dl className="cohort-review__fields">
      {Object.entries(fields).filter(([, value]) => hasValue(value)).map(([key, value]) => (
        <div key={key}>
          <dt>{fieldLabel(key)}</dt>
          <dd><ReviewValue value={value} /></dd>
        </div>
      ))}
    </dl>
  );
}

function CatalogReview({ issues, choices, disabled, onChoice, onProposeEdit, headingRef }) {
  if (!issues?.length) return null;

  return (
    <section className="cohort-review__catalog" aria-labelledby="catalog-review-heading">
      <h3 id="catalog-review-heading" ref={headingRef} tabIndex={-1}>Catalog review</h3>
      {issues.some((issue) => issue.options.length > 0) && (
        <p>Approve a mapping for an individual term or continue with it unresolved. Related concepts go through a draft correction because they may change who qualifies.</p>
      )}
      {issues.map((issue) => {
        const selection = choices?.[issue.id];
        return (
          <div className="cohort-review__catalog-issue" key={issue.id}>
            <h4>{issue.criterion_id} {issue.criterion_description}</h4>
            <p>{issue.reason}</p>
            {issue.options.length > 0 && (
              <ul className="cohort-review__catalog-options">
                {issue.options.map((option) => {
                  const approved = selection === option.concept_id;
                  const code = `${option.vocabulary_id} ${option.concept_code}`;
                  return (
                    <li key={option.concept_id}>
                      <div>
                        <strong>{option.concept_name}</strong> <code>{code}</code>
                        <p>{approved ? 'Mapping approved' : option.can_approve ? 'Matches the catalog term' : 'Related concept · may change eligibility'}</p>
                      </div>
                      {option.can_approve ? (
                        <button
                          className="btn btn--secondary btn--small"
                          aria-label={`${approved ? 'Undo mapping approval for' : 'Approve mapping for'} ${issue.criterion_id} ${code}`}
                          disabled={disabled}
                          onClick={() => onChoice(issue.id, approved ? null : option.concept_id)}
                        >
                          {approved ? 'Undo approval' : 'Approve mapping'}
                        </button>
                      ) : (
                        <button
                          className="btn btn--secondary btn--small"
                          aria-label={`Propose a draft edit for ${issue.criterion_id} using ${code}`}
                          disabled={disabled}
                          onClick={() => onProposeEdit(`Propose changing only ${issue.criterion_id} to use ${JSON.stringify(option.concept_name)} (${code}). Preserve the other eligibility and timing rules.`)}
                        >
                          Propose draft edit
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        );
      })}
    </section>
  );
}

function ConfirmUnresolvedMappings({ mappings, busy, error, onReview, onContinue }) {
  const dialog = useRef(null);

  useEffect(() => {
    dialog.current.showModal();
  }, []);

  function returnToReview() {
    dialog.current.close();
    onReview();
  }

  return (
    <dialog
      ref={dialog}
      className="cohort-review__mapping-dialog"
      aria-labelledby="unresolved-mappings-heading"
      aria-describedby="unresolved-mappings-intro"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) returnToReview();
      }}
    >
      <h3 id="unresolved-mappings-heading">Unresolved catalog mappings</h3>
      <p id="unresolved-mappings-intro">These terms still need a mapping decision. You can review them or finalize the draft with these terms unresolved. Your eligibility and timing rules stay as written.</p>
      <ul className="cohort-review__list">
        {mappings.map((issue) => (
          <li key={issue.id}>
            <strong>{issue.criterion_id} {issue.term || issue.criterion_description}</strong>
            <p>{issue.reason}</p>
          </li>
        ))}
      </ul>
      {error && <p className="cohort-review__error" role="alert">{error}</p>}
      <div className="cohort-review__actions">
        <button className="btn btn--primary" autoFocus disabled={busy} onClick={returnToReview}>
          Review mappings
        </button>
        <button className="btn btn--secondary" disabled={busy} onClick={onContinue}>
          {busy ? 'Finalizing draft…' : 'Continue with unresolved mappings'}
        </button>
      </div>
    </dialog>
  );
}

export default function CohortReview({ review, pendingAction, error, onDecision, onCatalogChoice }) {
  const [correction, setCorrection] = useState('');
  const heading = useRef(null);
  const changesHeading = useRef(null);
  const catalogHeading = useRef(null);
  const wording = STAGES[review.stage];
  const busy = pendingAction !== null;
  const hasCorrection = correction.trim().length > 0;
  const unresolved = review.unresolved_mappings ?? [];
  const {
    review_message: message,
    human_readable_summary: draft,
    targeted_csvs: sources,
    ...fields
  } = review.proposal;
  const changes = review.previousProposal && getReviewChanges(review.previousProposal, review.proposal);

  useEffect(() => {
    (changesHeading.current || heading.current)?.focus();
  }, []);

  return (
    <section className="card cohort-review" aria-labelledby="cohort-review-heading" aria-busy={busy}>
      <div className="cohort-review__heading">
        <h2 id="cohort-review-heading" tabIndex={-1} ref={heading}>{wording.title}</h2>
        <span>Review {Object.keys(STAGES).indexOf(review.stage) + 1} of 3</span>
      </div>
      {changes && (
        <section className="cohort-review__changes" aria-labelledby="review-changes-heading">
          <h3 id="review-changes-heading" tabIndex={-1} ref={changesHeading}>What changed</h3>
          {changes.length === 0 ? (
            <p>CORA returned the same proposal. Try a more specific correction if you still want to change it.</p>
          ) : (
            <ul className="cohort-review__change-list">
              {changes.map(({ path, before, after }) => (
                <li key={path.join('.')}>
                  <h4>{path.map(fieldLabel).join(' / ')}</h4>
                  <div className="cohort-review__comparison">
                    <div>
                      <span className="cohort-review__comparison-label">Before</span>
                      {hasValue(before) ? <ReviewValue value={before} /> : <span>None</span>}
                    </div>
                    <div>
                      <span className="cohort-review__comparison-label">After</span>
                      {hasValue(after) ? <ReviewValue value={after} /> : <span>None</span>}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      <p className="cohort-review__message">{typeof message === 'string' && message.trim() ? message : wording.intro}</p>
      {typeof draft === 'string' && draft.trim() && <p className="cohort-review__draft">{draft}</p>}

      <CatalogReview
        issues={review.catalog_review}
        choices={review.catalog_choices}
        disabled={busy || hasCorrection}
        onChoice={onCatalogChoice}
        onProposeEdit={setCorrection}
        headingRef={catalogHeading}
      />

      <ReviewFields fields={fields} />
      {review.stage === 'expansion' && (
        <div className="cohort-review__sources">
          <h3>Where I’ll look</h3>
          {Array.isArray(sources) && sources.length > 0 ? (
            <ul className="cohort-review__list">
              {sources.map((source, i) => (
                <li key={i}>
                  <strong>{source.dimension}</strong>
                  {source.csv_id && <span className="cohort-review__source">{source.csv_id}</span>}
                  {source.reason && <p>{source.reason}</p>}
                </li>
              ))}
            </ul>
          ) : <p>No catalog sources proposed yet.</p>}
        </div>
      )}

      <div className="cohort-review__controls">
        <label htmlFor="review-correction">What would you like to change?</label>
        <textarea
          id="review-correction"
          className="cohort-input__textarea"
          placeholder={wording.example}
          value={correction}
          onChange={(event) => setCorrection(event.target.value)}
          disabled={busy}
        />
        <p className="card__subtitle">CORA will update this proposal and wait for your approval again.</p>
        {error && !review.confirm_unresolved && <p className="cohort-review__error" role="alert">{error}</p>}
        {busy && (
          <p className="card__subtitle" role="status">
            {pendingAction === 'revise' ? 'Updating this proposal…' :
              pendingAction === 'catalog_choice' ? 'Saving the mapping decision…' :
              pendingAction === 'discard' ? 'Discarding this review…' : 'Preparing the next stage…'}
          </p>
        )}
        {unresolved.length > 0 && (
          <p className="card__subtitle">
            {unresolved.length} unresolved catalog {unresolved.length === 1 ? 'mapping' : 'mappings'} to confirm before finalizing.
          </p>
        )}
        <div className="cohort-review__actions">
          <button className="btn btn--primary" disabled={busy || hasCorrection} onClick={() => onDecision('approve')}>
            {wording.approval}
          </button>
          <button className="btn btn--secondary" disabled={busy || !hasCorrection} onClick={() => onDecision('revise', correction.trim())}>
            Apply corrections
          </button>
          <button className="btn btn--secondary" disabled={busy} onClick={() => onDecision('discard')}>
            Start over
          </button>
        </div>
      </div>
      {review.confirm_unresolved && (
        <ConfirmUnresolvedMappings
          mappings={unresolved}
          busy={busy}
          error={error}
          onReview={() => {
            onDecision('review_mappings');
            catalogHeading.current?.focus();
          }}
          onContinue={() => onDecision('continue_unresolved')}
        />
      )}
    </section>
  );
}
