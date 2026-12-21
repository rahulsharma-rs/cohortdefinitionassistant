import React from 'react';

/**
 * ReasoningTrace — Displays transparent reasoning steps with a thinking-process feel.
 */
export default function ReasoningTrace({ steps, activeTabId, activeStatus, isStepActive }) {
  if (!steps || steps.length === 0) {
    return (
      <div className="reasoning-empty">
        <div className="reasoning-empty__icon">🧠</div>
        <p className="reasoning-empty__title">{isStepActive ? activeStatus : 'Start with a cohort definition'}</p>
        <p className="reasoning-empty__subtitle">
          Review how CORA understood your request, the criteria it plans to use, and the first draft before refinement.
        </p>
      </div>
    );
  }

  // Map tab keys to strings found within the reasoning step names
  const matchMap = {
    inference: 'Inference',
    expansion: 'Expansion',
    drafting: 'Draft',
    refinement: 'Grounding',
    terminology: 'Terminology',
    verification: 'Verification',
    readiness: 'Readiness',
  };

  const filteredSteps = steps.filter(s => {
    if (!activeTabId) return true;
    const searchStr = matchMap[activeTabId];
    if (!searchStr) return false;
    return s.step.toLowerCase().includes(searchStr.toLowerCase());
  });

  return (
    <div className="reasoning-trace-container">
      {/* Thinking header */}
      <div className="reasoning-trace__header">
        <span className="reasoning-trace__header-icon">🧠</span>
        <span className="reasoning-trace__header-title">Agent Reasoning</span>
        <span className="reasoning-trace__header-count">
          {filteredSteps.length} step{filteredSteps.length !== 1 ? 's' : ''} recorded
        </span>
      </div>

      {/* Live thinking indicator when agent is actively processing */}
      {isStepActive && activeStatus && (
        <div className="reasoning-thinking">
          <div className="reasoning-thinking__shimmer"></div>
          <div className="reasoning-thinking__content">
            <div className="reasoning-thinking__dots">
              <span></span><span></span><span></span>
            </div>
            <span className="reasoning-thinking__text">{activeStatus}</span>
          </div>
        </div>
      )}

      {/* Reasoning timeline */}
      <div className="reasoning-timeline">
        {filteredSteps.length > 0 ? (
          filteredSteps.map((step, i) => {
            const isCompleted = step.status === 'completed';
            const isFailed = step.status === 'failed';
            const isActive = step.status === 'active' || step.status === 'running';

            return (
              <div 
                key={i} 
                className={`reasoning-step ${isCompleted ? 'reasoning-step--completed' : ''} ${isFailed ? 'reasoning-step--failed' : ''} ${isActive ? 'reasoning-step--active' : ''}`}
              >
                {/* Timeline connector */}
                {i < filteredSteps.length - 1 && (
                  <div className={`reasoning-step__connector ${isCompleted ? 'reasoning-step__connector--completed' : ''}`}></div>
                )}

                {/* Step indicator */}
                <div className={`reasoning-step__indicator ${isCompleted ? 'reasoning-step__indicator--completed' : ''} ${isFailed ? 'reasoning-step__indicator--failed' : ''}`}>
                  {isCompleted ? '✓' : isFailed ? '✕' : '●'}
                </div>

                {/* Step content */}
                <div className="reasoning-step__body">
                  <div className="reasoning-step__title">{step.step}</div>
                  <div className="reasoning-step__summary">{step.summary}</div>
                  {isFailed && (
                    <div className="reasoning-step__error">
                      ⚠️ {step.error || 'Step failed'}
                    </div>
                  )}
                </div>
              </div>
            );
          })
        ) : (
          <div className="reasoning-empty reasoning-empty--inline">
            <p className="reasoning-empty__subtitle">
              {isStepActive 
                ? 'Agent is thinking — reasoning will appear here momentarily...' 
                : 'No reasoning steps recorded for this stage yet.'}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
