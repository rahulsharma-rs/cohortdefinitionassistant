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
    description: 'Searches each criterion against the real EHR data catalog to ground speculative criteria in actual available data fields, codes, and patient counts.',
  },
  { 
    key: 'terminology', 
    label: 'Terminology', 
    subtitle: 'Code Mapping',
    icon: '🏷️',
    description: 'Maps each criterion to standard medical vocabularies — ICD-10, SNOMED CT, LOINC, RxNorm, and CPT — for interoperability and precise cohort extraction.',
  },
  { 
    key: 'verification', 
    label: 'Verification', 
    subtitle: 'Feasibility Check',
    icon: '✅',
    description: 'Validates every mapped criterion against the EHR catalog to confirm data availability, patient counts, and overall cohort feasibility.',
  },
  { 
    key: 'revision', 
    label: 'Revision', 
    subtitle: 'Criteria Adjustment',
    icon: '🔄',
    description: 'Automatically adjusts unsupported or partially-supported criteria based on verification results, substituting alternatives that exist in the EHR data.',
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
  activeStatus
}) {
  // Filter steps and add Results if available
  const visibleSteps = PIPELINE_STEPS.filter((step) => {
    if (step.key === 'revision' && !completedSteps.includes('revision') && activeStep !== 'revision') {
      return false;
    }
    if (step.key === 'refinement' && !completedSteps.includes('refinement') && activeStep !== 'refinement') {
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
      description: 'The completed, verified cohort definition with all criteria, terminology mappings, and feasibility verification results.',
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
              <div 
                className={`pipeline-tab ${isSelected ? 'pipeline-tab--active' : ''} ${isCompleted ? 'pipeline-tab--completed' : ''}`}
                onClick={() => onTabChange(tab.key)}
                title={tab.subtitle}
              >
                <div className={`pipeline-tab__dot ${isActive ? 'pulse-slow' : ''}`}>
                  {isCompleted ? '✓' : index + 1}
                </div>
                <div className="pipeline-tab__title">
                  {tab.label}
                </div>
              </div>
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
