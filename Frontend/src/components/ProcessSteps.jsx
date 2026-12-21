import React from 'react';

/**
 * Pipeline steps in order — with descriptions for transparency.
 */
const PIPELINE_STEPS = [
  { 
    key: 'inference', 
    label: 'Inference', 
    subtitle: 'Study Type Analysis',
    icon: '🔍',
    description: 'Analyzes your natural-language description to determine the study type (cohort, case-control, RCT, etc.) and identify the target population, primary outcomes, and key variables.',
  },
  { 
    key: 'expansion', 
    label: 'Expansion', 
    subtitle: 'Criteria Discovery',
    icon: '📋',
    description: 'Expands your input across 10 clinical dimensions — demographics, conditions, medications, procedures, labs, vitals, and more — using the EHR catalog to discover all relevant eligibility criteria.',
  },
  { 
    key: 'drafting', 
    label: 'Drafting', 
    subtitle: 'Cohort Structure Builder',
    icon: '📝',
    description: 'Constructs a structured cohort definition with inclusion/exclusion criteria, index events, temporal logic, and observation windows based on the expanded criteria.',
  },
  { 
    key: 'refinement', 
    label: 'Grounding', 
    subtitle: 'EHR Data Grounding',
    icon: '🎯',
    description: 'Looks up the approved search terms in their catalog domains and flags missing or ambiguous matches.',
  },
  { 
    key: 'terminology', 
    label: 'Terminology', 
    subtitle: 'Code Mapping',
    icon: '🏷️',
    description: 'Finds standard codes such as SNOMED CT, LOINC, and RxNorm. For diagnoses, it shows recorded ICD-10-CM source codes, or ICD-9-CM when the catalog has no ICD-10-CM mapping.',
  },
  { 
    key: 'verification', 
    label: 'Verification', 
    subtitle: 'Feasibility Check',
    icon: '✅',
    description: 'Checks which approved criteria have exact catalog evidence and what still requires patient-level verification.',
  },
  { 
    key: 'readiness',
    label: 'Readiness',
    subtitle: 'Remaining Checks',
    icon: '📋',
    description: 'Summarizes unresolved catalog matches and patient-level checks for the approved criteria.',
  },
];

// Export for use by ReasoningTrace
export { PIPELINE_STEPS };

/**
 * ProcessSteps — horizontal tab bar for the pipeline with agent info panel.
 */
export default function ProcessSteps({ 
  completedSteps, 
  activeStep, 
  activeTabId, 
  onTabChange, 
  hasResult,
  reviewStage
}) {
  // Filter steps and add Results if available
  const visibleSteps = PIPELINE_STEPS.filter((step) => {
    if (['readiness', 'refinement'].includes(step.key) && !completedSteps.includes(step.key) && activeStep !== step.key) {
      return false;
    }
    return true;
  });

  const tabs = [...visibleSteps];
  if (hasResult) {
    tabs.push({ 
      key: 'results', 
      label: 'Results', 
      subtitle: 'Final Output',
      icon: '🎯', 
      description: 'The approved cohort definition, exact catalog matches, and remaining checks.',
    });
  }

  // Find the full metadata for the currently selected tab
  const selectedStep = tabs.find(t => t.key === activeTabId) || tabs[0];
  const isStepActive = activeStep === selectedStep?.key;

  return (
    <div className="process-steps-container">

      {/* Pipeline tab bar */}
      <div className="horizontal-pipeline">
        {tabs.map((tab, index) => {
          const isCompleted = completedSteps.includes(tab.key);
          const isActive = activeStep === tab.key;
          const isSelected = activeTabId === tab.key;
        
          return (
            <React.Fragment key={tab.key}>
              <button
                type="button"
                className={`pipeline-tab ${isSelected ? 'pipeline-tab--active' : ''} ${isCompleted ? 'pipeline-tab--completed' : ''}`}
                onClick={() => onTabChange(tab.key)}
                title={tab.subtitle}
                aria-pressed={isSelected}
                disabled={!!reviewStage && reviewStage !== tab.key}
              >
                <div className={`pipeline-tab__dot ${isActive ? 'pulse-slow' : ''}`}>
                  {isCompleted ? '✓' : index + 1}
                </div>
                <div className="pipeline-tab__title">
                  {tab.label}
                </div>
              </button>
              {index < tabs.length - 1 && <div className="pipeline-connector" />}
            </React.Fragment>
          );
        })}
      </div>

      {/* Agent info panel — describes what the selected step does */}
      {selectedStep && selectedStep.key !== 'results' && (
        <div className={`agent-info-panel ${isStepActive ? 'agent-info-panel--active' : ''}`}>
          <div className="agent-info-panel__icon">{selectedStep.icon}</div>
          <div className="agent-info-panel__content">
            <div className="agent-info-panel__header">
              <span className="agent-info-panel__name">{selectedStep.label} Agent</span>
              <span className="agent-info-panel__subtitle">— {selectedStep.subtitle}</span>
              {isStepActive && (
                <span className="agent-info-panel__badge">
                  <span className="agent-info-panel__badge-dot"></span>
                  Running
                </span>
              )}
              {reviewStage === selectedStep.key && (
                <span className="agent-info-panel__badge">Waiting for your approval</span>
              )}
              {completedSteps.includes(selectedStep.key) && !isStepActive && (
                <span className="agent-info-panel__badge agent-info-panel__badge--done">
                  ✓ Complete
                </span>
              )}
            </div>
            <div className="agent-info-panel__description">{selectedStep.description}</div>
          </div>
        </div>
      )}
    </div>
  );
}
