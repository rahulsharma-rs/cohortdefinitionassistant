// Frontend configuration

// In production on the VM, this will be /cora/, during dev it's /
const basePath = import.meta.env.BASE_URL;
const stripTrailingSlash = (str) => str.endsWith('/') ? str.slice(0, -1) : str;
const apiPrefix = `${stripTrailingSlash(basePath)}/api`;

const config = {
  // API base URL — in dev mode, Vite proxies /api to Flask backend
  API_BASE_URL: import.meta.env.VITE_API_BASE_URL || apiPrefix,

  // SSE endpoint for streaming cohort refinement
  REFINE_ENDPOINT: `${apiPrefix}/refine-cohort`,
  REVIEW_ENDPOINT: `${apiPrefix}/refine-cohort/review`,
  EXPORT_PDF_ENDPOINT: `${apiPrefix}/refine-cohort/export-pdf`,

  // Sync endpoint (fallback)
  REFINE_SYNC_ENDPOINT: `${apiPrefix}/refine-cohort-sync`,

  // Health check
  HEALTH_ENDPOINT: `${apiPrefix}/health`,

  // Catalog summary
  CATALOG_ENDPOINT: `${apiPrefix}/catalog/summary`,
};

export default config;
