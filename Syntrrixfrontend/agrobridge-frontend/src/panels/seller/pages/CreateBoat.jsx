import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Box,
  Card,
  Typography,
  Stepper,
  Step,
  StepLabel,
  Button,
  Paper,
  TextField,
  Stack,
  Divider,
  Alert,
  IconButton,
} from '@mui/material';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  ReactFlowProvider,
  useReactFlow,
} from 'reactflow';
import 'reactflow/dist/style.css';
import Swal from 'sweetalert2';
import { useAuth } from '../../../context/AuthContext';
import { createBot, publishBot, updateBot } from '../../../api/bots';

const STEPS = ['Create Bot', 'Design', 'Publish'];

const DEFAULT_FLOW = {
  nodes: [
    {
      id: 'start',
      type: 'input',
      position: { x: 100, y: 80 },
      data: { label: 'Start (Bot Start)' },
    },
    {
      id: 'msg-1',
      type: 'default',
      position: { x: 100, y: 200 },
      data: { label: 'Message: Welcome', kind: 'message', text: 'Welcome' },
    },
    {
      id: 'name-1',
      type: 'default',
      position: { x: 100, y: 320 },
      data: { label: 'Name: Please share your good name', kind: 'name', prompt: 'Please share your good name.' },
    },
    {
      id: 'custom-1',
      type: 'default',
      position: { x: 100, y: 440 },
      data: { label: 'Custom Input: Share your feedback', kind: 'custom_input', prompt: 'Share your feedback' },
    },
    {
      id: 'msg-2',
      type: 'default',
      position: { x: 100, y: 560 },
      data: { label: 'Message: End', kind: 'message', text: 'End' },
    },
  ],
  edges: [
    { id: 'e-start-msg1', source: 'start', target: 'msg-1' },
    { id: 'e-msg1-name1', source: 'msg-1', target: 'name-1' },
    { id: 'e-name1-custom1', source: 'name-1', target: 'custom-1' },
    { id: 'e-custom1-msg2', source: 'custom-1', target: 'msg-2' },
  ],
  viewport: { x: 0, y: 0, zoom: 1 },
};

const EMPTY_FLOW = { nodes: [], edges: [], viewport: { x: 0, y: 0, zoom: 1 } };

const COMPONENTS = [
  { type: 'message', title: 'Message', subtitle: 'Send a message', defaultData: { kind: 'message', text: 'Welcome' } },
  { type: 'name', title: 'Name', subtitle: 'Ask for the name', defaultData: { kind: 'name', prompt: 'Please share your good name.' } },
  {
    type: 'phone',
    title: 'Contact Number',
    subtitle: 'Ask for contact / WhatsApp number',
    defaultData: { kind: 'phone', prompt: 'Please share your contact number.' },
  },
  {
    type: 'email',
    title: 'Email',
    subtitle: 'Ask for email address',
    defaultData: { kind: 'email', prompt: 'Please share your email address.' },
  },
  {
    type: 'data_storage_requirement',
    title: 'Data Storage Requirement',
    subtitle: 'Ask where/how to store data',
    defaultData: { kind: 'data_storage_requirement', prompt: 'Please share your data storage requirement.' },
  },
  { type: 'custom_input', title: 'Custom Input', subtitle: 'Ask custom input', defaultData: { kind: 'custom_input', prompt: 'Share your feedback' } },
  {
    type: 'yes_no',
    title: 'Yes/No Choice',
    subtitle: 'Ask a yes/no question with branching',
    defaultData: { kind: 'yes_no', prompt: 'Do you want to continue the chat?' },
  },
];

function FlowBuilder({ nodes, setNodes, edges, setEdges, loadingSuppliers, onSave }) {
  const wrapperRef = useRef(null);
  const idRef = useRef(1000);
  const [search, setSearch] = useState('');
  const [selectedNodeId, setSelectedNodeId] = useState(null);

  const { screenToFlowPosition } = useReactFlow();

  const selectedNode = useMemo(
    () => (selectedNodeId ? nodes.find((n) => n.id === selectedNodeId) : null),
    [nodes, selectedNodeId],
  );

  const onNodesChange = useCallback((changes) => setNodes((nds) => applyNodeChanges(changes, nds)), [setNodes]);
  const onEdgesChange = useCallback((changes) => setEdges((eds) => applyEdgeChanges(changes, eds)), [setEdges]);
  const onConnect = useCallback((connection) => setEdges((eds) => addEdge(connection, eds)), [setEdges]);

  const onDragStart = (event, componentType) => {
    event.dataTransfer.setData('application/agrobot-node', componentType);
    event.dataTransfer.effectAllowed = 'move';
  };

  const onDragOver = (event) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
  };

  const onDrop = (event) => {
    event.preventDefault();
    const type = event.dataTransfer.getData('application/agrobot-node');
    if (!type) return;
    const def = COMPONENTS.find((c) => c.type === type);
    if (!def) return;

    const bounds = wrapperRef.current?.getBoundingClientRect();
    const position = screenToFlowPosition({
      x: event.clientX - (bounds?.left || 0),
      y: event.clientY - (bounds?.top || 0),
    });

    const hasStart = nodes.some((n) => n.id === 'start');
    const id = `${type}-${idRef.current++}`;
    const data = { ...def.defaultData };
    const label =
      type === 'message'
        ? `Message: ${data.text || ''}`.trim()
        : type === 'yes_no'
          ? `Yes/No: ${(data.prompt || '').trim()}`.trim()
          : `${def.title}: ${(data.prompt || '').trim()}`.trim();

    const newNode = {
      id,
      type: 'default',
      position,
      data: { ...data, label },
    };

    // Add Start node automatically on first drop, and auto-connect dropped nodes
    const startNode = hasStart
      ? null
      : {
          id: 'start',
          type: 'input',
          position: { x: Math.max(40, position.x), y: Math.max(20, position.y - 140) },
          data: { label: 'Start (Bot Start)' },
        };

    const sourceId = (() => {
      const selected = selectedNodeId && nodes.some((n) => n.id === selectedNodeId) ? selectedNodeId : null;
      if (selected) return selected;
      if (!hasStart && startNode) return 'start';
      if (nodes.length === 0) return hasStart ? 'start' : 'start';
      return nodes[nodes.length - 1].id;
    })();

    setNodes((nds) => (startNode ? nds.concat(startNode, newNode) : nds.concat(newNode)));
    setEdges((eds) => {
      if (!sourceId) return eds;
      if (sourceId === id) return eds;
      const edgeId = `e-${sourceId}-${id}-${idRef.current++}`;
      return eds.concat({ id: edgeId, source: sourceId, target: id });
    });
    setSelectedNodeId(id);
  };

  const filteredComponents = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return COMPONENTS;
    return COMPONENTS.filter((c) => (c.title + ' ' + c.subtitle).toLowerCase().includes(q));
  }, [search]);

  const updateSelectedNodeData = (patch) => {
    if (!selectedNodeId) return;
    setNodes((nds) =>
      nds.map((n) => {
        if (n.id !== selectedNodeId) return n;
        const nextData = { ...(n.data || {}), ...patch };
        // Keep label in sync
        const kind = nextData.kind;
        let label = nextData.label || '';
        if (kind === 'message') label = `Message: ${nextData.text || ''}`.trim();
        if (kind === 'name') label = `Name: ${nextData.prompt || ''}`.trim();
        if (kind === 'phone') label = `Phone: ${nextData.prompt || ''}`.trim();
        if (kind === 'email') label = `Email: ${nextData.prompt || ''}`.trim();
        if (kind === 'data_storage_requirement') label = `Data Storage Requirement: ${nextData.prompt || ''}`.trim();
        if (kind === 'custom_input') label = `Custom Input: ${nextData.prompt || ''}`.trim();
        if (kind === 'yes_no') label = `Yes/No: ${nextData.prompt || ''}`.trim();
        return { ...n, data: { ...nextData, label } };
      }),
    );
  };

  return (
    <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '320px 1fr 320px' }, gap: 2 }}>
      {/* Left palette */}
      <Paper sx={{ p: 2, backgroundColor: '#0b1624', border: '1px solid rgba(148,163,184,0.15)' }}>
        <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1, color: '#e5e7eb' }}>
          Create Bot
        </Typography>
        <Typography variant="body2" sx={{ color: '#9ca3af', mb: 2 }}>
          Drag components onto the canvas and connect them visually.
        </Typography>
        <TextField
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search Component"
          size="small"
          fullWidth
          InputProps={{ sx: { backgroundColor: '#0f2339', color: '#e5e7eb' } }}
        />
        <Divider sx={{ borderColor: 'rgba(148,163,184,0.15)', my: 2 }} />
        <Stack spacing={1.25}>
          {filteredComponents.map((c) => (
            <Paper
              key={c.type}
              draggable
              onDragStart={(e) => onDragStart(e, c.type)}
              sx={{
                p: 1.5,
                cursor: 'grab',
                backgroundColor: '#0f172a',
                border: '1px solid rgba(148,163,184,0.15)',
                color: '#e5e7eb',
                '&:active': { cursor: 'grabbing' },
              }}
            >
              <Typography fontWeight={700} sx={{ fontSize: 14 }}>
                {c.title}
              </Typography>
              <Typography sx={{ color: '#9ca3af', fontSize: 12 }}>
                {c.subtitle}
              </Typography>
            </Paper>
          ))}
        </Stack>
        <Divider sx={{ borderColor: 'rgba(148,163,184,0.15)', my: 2 }} />
        <Stack spacing={1}>
          <Button
            variant="outlined"
            onClick={() => {
              setNodes(DEFAULT_FLOW.nodes);
              setEdges(DEFAULT_FLOW.edges);
              setSelectedNodeId(null);
            }}
            sx={{ textTransform: 'none', borderColor: 'rgba(148,163,184,0.25)', color: '#e5e7eb' }}
          >
            Reset to Example Flow
          </Button>
          <Button variant="contained" onClick={onSave} sx={{ textTransform: 'none', backgroundColor: '#0ea5e9' }}>
            Save & Continue
          </Button>
        </Stack>
      </Paper>

      {/* Canvas */}
      <Paper ref={wrapperRef} sx={{ height: 620, backgroundColor: '#ffffff' }} onDragOver={onDragOver} onDrop={onDrop}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onNodeClick={(_, node) => setSelectedNodeId(node.id)}
          fitView={nodes.length > 0}
        >
          <MiniMap />
          <Controls />
          <Background />
        </ReactFlow>
      </Paper>

      {/* Properties */}
      <Paper sx={{ p: 2, backgroundColor: '#0b1624', border: '1px solid rgba(148,163,184,0.15)' }}>
        <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1, color: '#e5e7eb' }}>
          Properties
        </Typography>
        {!selectedNode ? (
          <Typography variant="body2" sx={{ color: '#9ca3af' }}>
            Select a node to edit its content.
          </Typography>
        ) : (
          <Stack spacing={2}>
            <TextField
              label="Node ID"
              value={selectedNode.id}
              size="small"
              disabled
              InputLabelProps={{ sx: { color: '#9ca3af' } }}
              InputProps={{ sx: { backgroundColor: '#0f2339', color: '#e5e7eb' } }}
            />
            {selectedNode.data?.kind === 'message' ? (
              <TextField
                label="Message Text"
                value={selectedNode.data?.text || ''}
                onChange={(e) => updateSelectedNodeData({ text: e.target.value })}
                size="small"
                fullWidth
                InputLabelProps={{ sx: { color: '#9ca3af' } }}
                InputProps={{ sx: { backgroundColor: '#0f2339', color: '#e5e7eb' } }}
              />
            ) : (
              <TextField
                label={selectedNode.data?.kind === 'yes_no' ? 'Question' : 'Prompt'}
                value={selectedNode.data?.prompt || ''}
                onChange={(e) => updateSelectedNodeData({ prompt: e.target.value })}
                size="small"
                fullWidth
                InputLabelProps={{ sx: { color: '#9ca3af' } }}
                InputProps={{ sx: { backgroundColor: '#0f2339', color: '#e5e7eb' } }}
                helperText={selectedNode.data?.kind === 'yes_no' ? 'Connect "Yes" edge to continue flow, "No" edge to end chat' : ''}
                FormHelperTextProps={{ sx: { color: '#9ca3af', fontSize: '0.75rem' } }}
              />
            )}
          </Stack>
        )}
      </Paper>
    </Box>
  );
}

function WhatsAppAutomation() {
  const { user } = useAuth();
  const [activeStep, setActiveStep] = useState(0);
  const [error, setError] = useState('');
  const [botId, setBotId] = useState(null);

  // Build step state
  const [nodes, setNodes] = useState(EMPTY_FLOW.nodes);
  const [edges, setEdges] = useState(EMPTY_FLOW.edges);

  // Design step state
  const [design, setDesign] = useState({
    chatHeaderTitle: 'Chat with us',
    chatbotName: 'Agro Bot',
    primaryColor: '#0ea5e9',
    position: 'bottom-right',
  });

  // Publish state
  const script = useMemo(() => {
    if (!botId) return '';
    const base = window.location.origin;
    return `<script>
(function (w, d) {
  var s = d.createElement('script');
  s.async = true;
  s.src = '${base}/api/bots/widget.js?bot_id=${botId}';
  d.head.appendChild(s);
})(window, document);
</script>`;
  }, [botId]);

  useEffect(() => {
    setError('');
  }, [activeStep]);

  const onNodesChange = (changes) => setNodes((nds) => applyNodeChanges(changes, nds));
  const onEdgesChange = (changes) => setEdges((eds) => applyEdgeChanges(changes, eds));
  const onConnect = (connection) => setEdges((eds) => addEdge(connection, eds));

  const validateFlow = () => {
    if (nodes.length === 0) return 'Please drag and drop at least one component onto the canvas.';
    const hasStart = nodes.some((n) => n.id === 'start');
    if (!hasStart) return 'Flow must include a Start node (id: start).';
    return '';
  };

  const handleSaveBuild = async () => {
    const validationError = validateFlow();
    if (validationError) {
      setError(validationError);
      return;
    }

    try {
      setError('');
      const payload = {
        name: `Bot - ${user?.full_name || 'Seller'}`,
        flow: { nodes, edges },
        design,
      };

      let resp;
      if (!botId) {
        resp = await createBot(payload);
        if (!resp?.success) throw new Error(resp?.message || 'Failed to create bot');
        setBotId(resp.data?.bot_id);
      } else {
        resp = await updateBot(botId, payload);
        if (!resp?.success) throw new Error(resp?.message || 'Failed to update bot');
      }

      await Swal.fire({
        icon: 'success',
        title: 'Saved',
        text: 'Bot flow saved successfully.',
        timer: 1500,
        showConfirmButton: false,
      });

      setActiveStep(1);
    } catch (e) {
      setError(e.message || 'Failed to save bot.');
    }
  };

  const handleSaveDesign = async () => {
    if (!botId) {
      setError('Please save the bot flow first.');
      return;
    }
    try {
      const resp = await updateBot(botId, { design });
      if (!resp?.success) throw new Error(resp?.message || 'Failed to save design');
      await Swal.fire({
        icon: 'success',
        title: 'Saved',
        text: 'Design saved successfully.',
        timer: 1200,
        showConfirmButton: false,
      });
      setActiveStep(2);
    } catch (e) {
      setError(e.message || 'Failed to save design.');
    }
  };

  const handlePublish = async () => {
    if (!botId) {
      setError('Please save the bot first.');
      return;
    }
    try {
      const resp = await publishBot(botId);
      if (!resp?.success) throw new Error(resp?.message || 'Failed to publish bot');
      await Swal.fire({
        icon: 'success',
        title: 'Published',
        text: 'Bot published successfully.',
        timer: 1200,
        showConfirmButton: false,
      });
    } catch (e) {
      setError(e.message || 'Failed to publish.');
    }
  };

  return (
    <Box sx={{ p: { xs: 1.5, md: 3 }, backgroundColor: '#020617', minHeight: '100vh', color: '#e5e7eb' }}>
      <Card
        sx={{
          backgroundColor: '#0f172a',
          borderRadius: 2,
          border: '1px solid rgba(148, 163, 184, 0.25)',
          boxShadow: '0 20px 45px rgba(15,23,42,0.85)',
          p: { xs: 2, md: 3 },
        }}
      >
        <Typography variant="h5" fontWeight={700} sx={{ mb: 2, color: '#e5e7eb' }}>
          Create Boat
        </Typography>

        <Stepper activeStep={activeStep} sx={{ mb: 3 }}>
          {STEPS.map((label) => (
            <Step key={label}>
              <StepLabel sx={{ color: '#e5e7eb' }}>{label}</StepLabel>
            </Step>
          ))}
        </Stepper>

        {error && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError('')}>
            {error}
          </Alert>
        )}

        {activeStep === 0 && (
          <ReactFlowProvider>
            <FlowBuilder nodes={nodes} setNodes={setNodes} edges={edges} setEdges={setEdges} onSave={handleSaveBuild} />
          </ReactFlowProvider>
        )}

        {activeStep === 1 && (
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '1fr 1fr' }, gap: 2 }}>
            <Paper sx={{ p: 2, backgroundColor: '#0b1624', border: '1px solid rgba(148,163,184,0.15)' }}>
              <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 2 }}>
                Design
              </Typography>
              <Stack spacing={2}>
                <TextField
                  label="Chat Header Title"
                  value={design.chatHeaderTitle}
                  onChange={(e) => setDesign((p) => ({ ...p, chatHeaderTitle: e.target.value }))}
                  fullWidth
                  InputLabelProps={{ sx: { color: '#9ca3af' } }}
                  InputProps={{ sx: { color: '#e5e7eb', backgroundColor: '#0f2339' } }}
                />
                <TextField
                  label="Chatbot Name"
                  value={design.chatbotName}
                  onChange={(e) => setDesign((p) => ({ ...p, chatbotName: e.target.value }))}
                  fullWidth
                  InputLabelProps={{ sx: { color: '#9ca3af' } }}
                  InputProps={{ sx: { color: '#e5e7eb', backgroundColor: '#0f2339' } }}
                />
                <TextField
                  label="Primary Color"
                  value={design.primaryColor}
                  onChange={(e) => setDesign((p) => ({ ...p, primaryColor: e.target.value }))}
                  fullWidth
                  helperText="Hex color (e.g. #0ea5e9)"
                  FormHelperTextProps={{ sx: { color: '#9ca3af' } }}
                  InputLabelProps={{ sx: { color: '#9ca3af' } }}
                  InputProps={{ sx: { color: '#e5e7eb', backgroundColor: '#0f2339' } }}
                />
              </Stack>
              <Box sx={{ mt: 2, display: 'flex', gap: 1, justifyContent: 'flex-end' }}>
                <Button onClick={() => setActiveStep(0)} sx={{ textTransform: 'none', color: '#9ca3af' }}>
                  Back
                </Button>
                <Button variant="contained" onClick={handleSaveDesign} sx={{ textTransform: 'none', backgroundColor: '#0ea5e9' }}>
                  Save & Continue
                </Button>
              </Box>
            </Paper>

            <Paper sx={{ p: 2, backgroundColor: '#0b1624', border: '1px solid rgba(148,163,184,0.15)' }}>
              <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 2 }}>
                Preview (basic)
              </Typography>
              <Box
                sx={{
                  border: '1px solid rgba(148,163,184,0.2)',
                  borderRadius: 2,
                  overflow: 'hidden',
                  backgroundColor: '#0f172a',
                }}
              >
                <Box sx={{ p: 2, backgroundColor: design.primaryColor, color: '#fff' }}>
                  <Typography variant="subtitle1" fontWeight={700}>
                    {design.chatHeaderTitle}
                  </Typography>
                  <Typography variant="caption">{design.chatbotName}</Typography>
                </Box>
                <Box sx={{ p: 2, color: '#e5e7eb' }}>
                  <Typography variant="body2" sx={{ color: '#9ca3af' }}>
                    Widget appearance preview (runner UI is rendered after Publish).
                  </Typography>
                </Box>
              </Box>
            </Paper>
          </Box>
        )}

        {activeStep === 2 && (
          <Paper sx={{ p: 2, backgroundColor: '#0b1624', border: '1px solid rgba(148,163,184,0.15)' }}>
            <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>
              Publish
            </Typography>
            <Typography variant="body2" sx={{ color: '#9ca3af', mb: 2 }}>
              Click Publish to generate an embeddable script for any HTML page.
            </Typography>

            <Box sx={{ display: 'flex', gap: 1, mb: 2 }}>
              <Button onClick={() => setActiveStep(1)} sx={{ textTransform: 'none', color: '#9ca3af' }}>
                Back
              </Button>
              <Button variant="contained" onClick={handlePublish} sx={{ textTransform: 'none', backgroundColor: '#0ea5e9' }}>
                Publish Bot
              </Button>
            </Box>

            <Divider sx={{ borderColor: 'rgba(148,163,184,0.15)', mb: 2 }} />

            <Typography variant="subtitle2" sx={{ color: '#e5e7eb', mb: 1 }}>
              Embed Script
            </Typography>
            <TextField
              value={script}
              fullWidth
              multiline
              minRows={6}
              InputProps={{ sx: { fontFamily: 'monospace', fontSize: 12, color: '#e5e7eb', backgroundColor: '#0f2339' } }}
            />
            <Box sx={{ mt: 1, display: 'flex', justifyContent: 'flex-end' }}>
              <IconButton
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(script);
                    await Swal.fire({
                      icon: 'success',
                      title: 'Copied',
                      timer: 900,
                      showConfirmButton: false,
                    });
                  } catch {
                    // ignore
                  }
                }}
                sx={{ color: '#9ca3af' }}
                title="Copy"
              >
                <ContentCopyIcon />
              </IconButton>
            </Box>
          </Paper>
        )}
      </Card>
    </Box>
  );
}

export default WhatsAppAutomation;


