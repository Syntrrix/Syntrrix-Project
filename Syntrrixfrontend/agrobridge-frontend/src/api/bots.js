import apiClient from './client';

export const fetchBots = async () => {
  const { data } = await apiClient.get('bots/');
  return data;
};

export const createBot = async (payload) => {
  const { data } = await apiClient.post('bots/', payload);
  return data;
};

export const updateBot = async (botId, payload) => {
  const { data } = await apiClient.put(`bots/?bot_id=${botId}`, payload);
  return data;
};

export const publishBot = async (botId) => {
  const { data } = await apiClient.post(`bots/publish/?bot_id=${botId}`);
  return data;
};

export const fetchPublishedBot = async (botId) => {
  const { data } = await apiClient.get(`bots/public/?bot_id=${botId}`);
  return data;
};

// Public: submit a bot-captured entry (no auth token required)
export const submitBotEntry = async (botId, payload) => {
  const { data } = await apiClient.post(`bots/entry/?bot_id=${botId}`, payload);
  return data;
};


