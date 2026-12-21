import React, { useState } from 'react';
import CohortInput from './components/CohortInput';
import ProcessSteps from './components/ProcessSteps';
import CohortReview from './components/CohortReview';
import RefinedCohortDisplay from './components/RefinedCohortDisplay';
import ReasoningTrace from './components/ReasoningTrace';
import { reviewCohort } from './services/api';

const REVIEW_STAGES = ['inference', 'expansion', 'drafting'];

/**
 * Main App — orchestrates all components.
 */
export default function App() {
  const [pendingAction, setPendingAction] = useState(null);
  const [completedSteps, setCompletedSteps] = useState([]);
  const [activeStep, setActiveStep] = useState(null);
  const [activeStatus, setActiveStatus] = useState('');
  const [activeTabId, setActiveTabId] = useState('inference');
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [reasoningSteps, setReasoningSteps] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [review, setReview] = useState(null);
  const isLoading = pendingAction !== null;

  function resetWorkflow() {
    setReview(null);
    setCompletedSteps([]);
    setActiveStep(null);
    setActiveStatus('');
    setActiveTabId('inference');
    setReasoningSteps([]);
    setResult(null);
    setError(null);
  }

  function showReview(proposal) {
    setReview(proposal);
    setActiveTabId(proposal.stage);
    setReasoningSteps(proposal.reasoning_steps);
    setCompletedSteps(REVIEW_STAGES.slice(0, REVIEW_STAGES.indexOf(proposal.stage)));
  }

  function handleAutomaticStep(step) {
    setReview(null);
    setActiveStep(step.node);
    setActiveTabId(step.node);
    setActiveStatus(step.intelligent_status || 'Refining the cohort…');
    setReasoningSteps(step.reasoning_steps || []);
    setCompletedSteps((previous) => [...new Set([...previous, ...REVIEW_STAGES, step.node])]);
  }

  async function sendReview(payload) {
    setPendingAction(payload.action);
    setError(null);

    try {
      const response = await reviewCohort(payload, handleAutomaticStep);
      if (response.type === 'review') {
        const previousProposal = payload.action === 'revise' ? review.proposal :
          response.stage === review?.stage ? review.previousProposal : undefined;
        showReview({ ...response, previousProposal });
      } else if (response.type === 'result') {
        setReview(null);
        setResult(response);
        setActiveTabId('results');
        setReasoningSteps(response.reasoning_steps || []);
      } else if (response.type === 'discarded') {
        resetWorkflow();
      }
    } catch (failure) {
      if (failure.review || review) showReview(failure.review || review);
      setError(failure.message);
    } finally {
      setPendingAction(null);
      setActiveStep(null);
      setActiveStatus('');
    }
  }

  function handleSubmit(userInput, model) {
    resetWorkflow();
    setActiveStep('inference');
    setActiveStatus('Reading your cohort definition…');
    sendReview({ action: 'start', user_input: userInput, model });
  }

  function handleReview(action, correction) {
    if (action === 'review_mappings') {
      setReview((current) => ({ ...current, confirm_unresolved: false }));
      return;
    }
    const payload = { action, correction, review_id: review.review_id, version: review.version };
    if (action === 'continue_unresolved') {
      payload.action = 'approve';
      payload.unresolved_mapping_ids = review.unresolved_mappings.map((issue) => issue.id);
    }
    sendReview(payload);
  }

  function handleCatalogChoice(issueId, conceptId) {
    sendReview({
      action: 'catalog_choice', issue_id: issueId, concept_id: conceptId,
      review_id: review.review_id, version: review.version,
    });
  }

  return (
    <div className="app-container">
      {/* Header */}
      <header className="app-header">
        <div className="app-header__brand">
          <button 
            className="btn btn--secondary btn--small"
            onClick={() => setIsSidebarCollapsed(!isSidebarCollapsed)}
            title={isSidebarCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
          >
            {isSidebarCollapsed ? '→' : '←'}
          </button>
          <div className="app-header__icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
              <path d="M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
          </div>
          <h1>AI Cohort Refinement Assistant</h1>
        </div>
        <div className="app-header-actions">
           {/* Placeholder for future header actions */}
        </div>
      </header>

      <div className="main-app-body">
        {/* Sidebar */}
        <aside className={`sidebar ${isSidebarCollapsed ? 'sidebar--collapsed' : ''}`}>
          <div className="sidebar-content">
            <CohortInput onSubmit={handleSubmit} isLoading={isLoading} isReviewing={!!review} />

            {error && !review && (
              <div className="card" role="alert" style={{ background: 'var(--color-error-bg)', borderColor: 'var(--color-error)', marginTop: 'var(--space-md)' }}>
                <div className="card__header">
                  <span style={{ fontSize: '1.2rem' }}>⚠️</span>
                  <div className="card__title" style={{ color: 'var(--color-error)' }}>Error</div>
                </div>
                <div className="card__subtitle">{error}</div>
              </div>
            )}
          </div>
        </aside>

        {/* Main Content Area */}
        <main className="content-main">
          <ProcessSteps
            completedSteps={completedSteps}
            activeStep={activeStep}
            activeTabId={activeTabId}
            onTabChange={setActiveTabId}
            hasResult={!!result}
            reviewStage={review?.stage}
          />

          <div className="tab-content">
            {review ? (
              <CohortReview
                key={`${review.review_id}:${review.version}`}
                review={review}
                pendingAction={pendingAction}
                error={error}
                onDecision={handleReview}
                onCatalogChoice={handleCatalogChoice}
              />
            ) : activeTabId === 'results' && result ? (
              <RefinedCohortDisplay result={result} />
            ) : (
              <ReasoningTrace 
                steps={reasoningSteps} 
                activeTabId={activeTabId}
                activeStatus={activeStatus}
                isStepActive={activeStep === activeTabId}
              />
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
