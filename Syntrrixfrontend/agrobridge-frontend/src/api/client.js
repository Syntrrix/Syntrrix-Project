import axios from 'axios';
import { clearAuthState, getAccessToken } from '../utils/storage';

// const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://3.110.156.7/api/';
const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://127.0.0.1:8000/api/';


// const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://43.205.253.172:8000/api/';

const DEFAULT_TIMEOUT = 15000;

const extractErrorMessage = (payload) => {
  if (!payload) {
    return 'Unexpected error occurred. Please try again.';
  }
  if (typeof payload === 'string') {
    return payload;
  }
  if (payload.message) {
    return payload.message;
  }
  if (payload.errors) {
    if (Array.isArray(payload.errors)) {
      return payload.errors.join(', ');
    }
    if (typeof payload.errors === 'object') {
      return Object.values(payload.errors)
        .flat()
        .join(', ');
    }
  }
  return 'Unexpected error occurred. Please try again.';
};

// Create a pre-configured axios instance
const axiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: DEFAULT_TIMEOUT,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
});

// Attach auth token & allow per-request overrides
axiosInstance.interceptors.request.use(
  (config) => {
    const token = getAccessToken();
    if (token) {
      config.headers = config.headers || {};
      config.headers.Authorization = `Bearer ${token}`;
    }

    // CRITICAL: For FormData, delete Content-Type to let axios set it with boundary
    if (config.data instanceof FormData) {
      delete config.headers['Content-Type'];
      delete config.headers['content-type'];
    }

    // Support custom timeout/header overrides via config.meta
    if (config.meta && typeof config.meta.timeout === 'number') {
      config.timeout = config.meta.timeout;
    }

    return config;
  },
  (error) => Promise.reject(error),
);

// Centralized error handling
axiosInstance.interceptors.response.use(
  (response) => response,
  (error) => {
    const { response, code, message } = error;

    // Network / timeout errors
    if (!response) {
      const timeoutOrNetworkError = new Error(
        code === 'ECONNABORTED'
          ? 'Request timed out. Please try again.'
          : message || 'Network error. Please check your connection.',
      );
      timeoutOrNetworkError.status = code === 'ECONNABORTED' ? 408 : 0;
      throw timeoutOrNetworkError;
    }

    const { status, data } = response;

    if (status === 401) {
      clearAuthState();
    }

    const wrappedError = new Error(extractErrorMessage(data));
    wrappedError.status = status;
    wrappedError.data = data;
    throw wrappedError;
  },
);

// Keep the same public API used by the rest of the app
const request = async (method, path, body, options = {}) => {
  const { headers, timeout, ...restOptions } = options || {};

  // If body is FormData, don't set Content-Type header (axios will set it with boundary)
  let requestHeaders = {};
  if (body instanceof FormData) {
    // For FormData, let axios set Content-Type automatically with boundary
    // Don't set any Content-Type header - axios will handle it
    // Only merge custom headers that don't include Content-Type
    if (headers) {
      Object.keys(headers).forEach((key) => {
        if (key.toLowerCase() !== 'content-type') {
          requestHeaders[key] = headers[key];
        }
      });
    }
    // Explicitly delete Content-Type from axios instance defaults for this request
    requestHeaders = { ...requestHeaders };
  } else {
    // For JSON, use default headers
    requestHeaders['Content-Type'] = 'application/json';
    if (headers) {
      Object.assign(requestHeaders, headers);
    }
  }

  const config = {
    url: path,
    method,
    data: body,
    // Pass custom timeout via meta so interceptor can read it
    meta: timeout ? { timeout } : undefined,
    ...restOptions,
  };

  // For FormData, don't set Content-Type at all - let axios handle it
  if (body instanceof FormData) {
    // Don't set any headers - axios will automatically set Content-Type with boundary
    config.headers = requestHeaders; // Only non-Content-Type headers
  } else {
    config.headers = requestHeaders;
  }

  const response = await axiosInstance.request(config);

  // Match previous shape: { data }
  return { data: response.data };
};

const apiClient = {
  get: (path, options) => request('GET', path, null, options),
  post: (path, body, options) => request('POST', path, body, options),
  put: (path, body, options) => request('PUT', path, body, options),
  patch: (path, body, options) => request('PATCH', path, body, options),
  delete: (path, options) => request('DELETE', path, null, options),
};

export default apiClient;



