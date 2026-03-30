import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Box, Button, Paper, TextField, Typography } from '@mui/material';
import SendIcon from '@mui/icons-material/Send';
import { fetchPublishedBot, submitBotEntry } from '../../api/bots';

function getNextNodeId(edges, sourceId, label = null) {
  const out = (edges || []).filter((e) => e.source === sourceId);
  if (label) {
    // Find edge with matching label (for yes/no branching)
    const labeled = out.find((e) => {
      const edgeLabel = (e.label || '').toLowerCase();
      return edgeLabel === label.toLowerCase() || (label === 'yes' && edgeLabel === '') || (label === 'yes' && !out.find((e2) => e2.label && e2.label.toLowerCase() === 'no'));
    });
    if (labeled) return labeled.target;
    // If no labeled edge found and looking for "no", check if there's a second edge
    if (label === 'no' && out.length > 1) {
      const noEdge = out.find((e) => (e.label || '').toLowerCase() === 'no') || out[1];
      return noEdge.target;
    }
  }
  return out.length > 0 ? out[0].target : null;
}

function BotWidget() {
  const [params] = useSearchParams();
  const botId = params.get('bot_id');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [bot, setBot] = useState(null);

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [currentNodeId, setCurrentNodeId] = useState('start');
  const [waitingForInput, setWaitingForInput] = useState(false);
  const [collected, setCollected] = useState({});
  const [submitted, setSubmitted] = useState(false);
  const submittingRef = useRef(false);

  const design = bot?.design || {};
  const primaryColor = design.primaryColor || '#0ea5e9';
  const headerTitle = design.chatHeaderTitle || 'Chat with us';
  const botName = design.chatbotName || 'Bot';

  const flow = bot?.flow || {};
  const nodesById = useMemo(() => {
    const map = {};
    (flow.nodes || []).forEach((n) => {
      map[n.id] = n;
    });
    return map;
  }, [flow.nodes]);

  useEffect(() => {
    const load = async () => {
      if (!botId) {
        setError('bot_id is required');
        setLoading(false);
        return;
      }
      try {
        const resp = await fetchPublishedBot(botId);
        if (!resp?.success) throw new Error(resp?.message || 'Failed to load bot');
        setBot(resp.data);
        setMessages([
          { type: 'bot', text: 'Welcome 👋' },
        ]);
        setCurrentNodeId('start');
        setCollected({});
        setSubmitted(false);
        submittingRef.current = false;
      } catch (e) {
        setError(e.message || 'Failed to load bot');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [botId]);

  useEffect(() => {
    if (!bot || loading || error) return;

    const node = nodesById[currentNodeId];
    if (!node) {
      // if missing, stop
      setWaitingForInput(false);
      return;
    }

    // Start node: just advance
    if (node.id === 'start') {
      const nextId = getNextNodeId(flow.edges, node.id);
      if (nextId) setCurrentNodeId(nextId);
      return;
    }

    const kind = node.data?.kind;
    if (kind === 'message') {
      const text = node.data?.text || node.data?.label || '...';
      setMessages((prev) => [...prev, { type: 'bot', text }]);
      setWaitingForInput(false);
      const nextId = getNextNodeId(flow.edges, node.id);
      if (nextId) {
        setTimeout(() => setCurrentNodeId(nextId), 250);
      } else {
        // Flow ended on a message node
        setWaitingForInput(false);
        void submitIfComplete(null, collected);
      }
      return;
    }

    if (kind === 'yes_no') {
      const prompt = node.data?.prompt || node.data?.label || 'Do you want to continue?';
      setMessages((prev) => [...prev, { type: 'bot', text: prompt }]);
      setWaitingForInput('yes_no'); // Special state for buttons
      return;
    }

    if (kind === 'name' || kind === 'phone' || kind === 'email' || kind === 'data_storage_requirement' || kind === 'custom_input') {
      const prompt = node.data?.prompt || node.data?.label || 'Please enter a value';
      setMessages((prev) => [...prev, { type: 'bot', text: prompt }]);
      setWaitingForInput(true);
      return;
    }
  }, [bot, loading, error, currentNodeId, nodesById, flow.edges]);

  const submitIfComplete = async (nextNodeId, collectedSnapshot) => {
    if (!botId) return;
    if (submitted) return;
    if (submittingRef.current) return;

    // only submit when there is no next node (end of flow)
    if (nextNodeId) return;

    const snapshot = collectedSnapshot || collected || {};
    const full_name = (snapshot.name || '').trim();
    const mobile_number = (snapshot.phone || '').trim();
    const email = (snapshot.email || '').trim();

    // Only submit if we have the required Customer fields
    if (!full_name || !mobile_number || !email) return;

    submittingRef.current = true;
    try {
      await submitBotEntry(botId, {
        full_name,
        mobile_number,
        email,
        extra: {
          data_storage_requirement: snapshot.data_storage_requirement || '',
          custom_input: snapshot.custom_input || '',
        },
      });
      setSubmitted(true);
      setMessages((prev) => [...prev, { type: 'bot', text: 'Thanks! Your details have been submitted.' }]);
    } catch (e) {
      // Non-blocking: show a message but keep the chat usable
      setMessages((prev) => [...prev, { type: 'bot', text: e.message || 'Failed to submit details.' }]);
    } finally {
      submittingRef.current = false;
    }
  };

  const handleYesNoChoice = (choice) => {
    if (waitingForInput !== 'yes_no') return;
    const choiceText = choice === 'yes' ? 'Yes' : 'No';
    setMessages((prev) => [...prev, { type: 'user', text: choiceText }]);
    setWaitingForInput(false);

    const node = nodesById[currentNodeId];
    const kind = node?.data?.kind;
    let nextCollected = collected;
    if (kind === 'yes_no') {
      nextCollected = { ...(collected || {}), yes_no: choice };
      setCollected(nextCollected);
    }

    const nextId = getNextNodeId(flow.edges, currentNodeId, choice);
    if (nextId) {
      setCurrentNodeId(nextId);
    } else {
      // No edge found for this choice - end chat
      if (choice === 'no') {
        setMessages((prev) => [...prev, { type: 'bot', text: 'Thank you for your time. Chat ended.' }]);
        setWaitingForInput(false);
      } else {
        // Yes but no edge - end flow
        void submitIfComplete(null, nextCollected);
      }
    }
  };

  const handleSend = () => {
    if (!waitingForInput || waitingForInput === 'yes_no') return;
    const value = input.trim();
    if (!value) return;
    setMessages((prev) => [...prev, { type: 'user', text: value }]);
    setInput('');
    setWaitingForInput(false);

    const node = nodesById[currentNodeId];
    const kind = node?.data?.kind;
    let nextCollected = collected;
    if (kind) {
      nextCollected = { ...(collected || {}), [kind]: value };
      setCollected(nextCollected);
    }

    const nextId = getNextNodeId(flow.edges, currentNodeId);
    if (nextId) {
      setCurrentNodeId(nextId);
    } else {
      // End of flow after input
      void submitIfComplete(null, nextCollected);
    }
  };

  if (loading) {
    return (
      <Box sx={{ p: 2, fontFamily: 'sans-serif' }}>
        <Typography variant="body2">Loading...</Typography>
      </Box>
    );
  }

  if (error) {
    return (
      <Box sx={{ p: 2 }}>
        <Typography variant="body2" color="error">
          {error}
        </Typography>
      </Box>
    );
  }

  return (
    <Paper
      elevation={0}
      sx={{
        height: '100vh',
        width: '100vw',
        borderRadius: 0,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        backgroundColor: '#0f172a',
      }}
    >
      <Box sx={{ p: 2, backgroundColor: primaryColor, color: '#fff' }}>
        <Typography variant="subtitle1" fontWeight={700}>
          {headerTitle}
        </Typography>
        <Typography variant="caption">{botName}</Typography>
      </Box>

      <Box
        sx={{
          flex: 1,
          minHeight: 0,
          p: 2,
          overflowY: 'auto',
          color: '#e5e7eb',
          '&::-webkit-scrollbar': { display: 'none' },
          scrollbarWidth: 'none',
          msOverflowStyle: 'none',
        }}
      >
        {messages.map((m, idx) => (
          <Box
            key={idx}
            sx={{
              mb: 1.25,
              display: 'flex',
              justifyContent: m.type === 'user' ? 'flex-end' : 'flex-start',
            }}
          >
            <Box
              sx={{
                maxWidth: '85%',
                px: 1.5,
                py: 1,
                borderRadius: 2,
                backgroundColor: m.type === 'user' ? primaryColor : '#1e293b',
                color: '#fff',
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
                fontSize: 14,
              }}
            >
              {m.text}
            </Box>
          </Box>
        ))}
      </Box>

      <Box sx={{ p: 2, borderTop: '1px solid rgba(148,163,184,0.2)' }}>
        {waitingForInput === 'yes_no' ? (
          <Box sx={{ display: 'flex', gap: 2, justifyContent: 'center' }}>
            <Button
              variant="contained"
              onClick={() => handleYesNoChoice('yes')}
              sx={{
                backgroundColor: '#10b981',
                color: '#fff',
                px: 4,
                py: 1,
                textTransform: 'none',
                fontWeight: 600,
                '&:hover': { backgroundColor: '#059669' },
              }}
            >
              Yes
            </Button>
            <Button
              variant="contained"
              onClick={() => handleYesNoChoice('no')}
              sx={{
                backgroundColor: '#ef4444',
                color: '#fff',
                px: 4,
                py: 1,
                textTransform: 'none',
                fontWeight: 600,
                '&:hover': { backgroundColor: '#dc2626' },
              }}
            >
              No
            </Button>
          </Box>
        ) : (
          <Box sx={{ display: 'flex', gap: 1 }}>
            <TextField
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={waitingForInput ? 'Type your response...' : 'Waiting...'}
              fullWidth
              disabled={!waitingForInput}
              size="small"
              onKeyPress={(e) => {
                if (e.key === 'Enter' && waitingForInput && input.trim()) {
                  handleSend();
                }
              }}
              InputProps={{
                sx: { backgroundColor: '#0b1624', color: '#e5e7eb' },
              }}
            />
            <Button
              variant="contained"
              onClick={handleSend}
              disabled={!waitingForInput || !input.trim()}
              sx={{ backgroundColor: primaryColor, minWidth: 44, px: 1.5 }}
            >
              <SendIcon fontSize="small" />
            </Button>
          </Box>
        )}
      </Box>
    </Paper>
  );
}

export default BotWidget;


