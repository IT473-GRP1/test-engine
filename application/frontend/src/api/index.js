import { mockApi } from './mockApi.js';
import { realApi } from './realApi.js';

// Defaults to the mock API. Set VITE_USE_MOCK_API=false to use the FastAPI backend.
export const USE_MOCK_API = import.meta.env.VITE_USE_MOCK_API !== 'false';

export const api = USE_MOCK_API ? mockApi : realApi;

export { ORDER_STATUSES, WAREHOUSE } from './mockApi.js';
