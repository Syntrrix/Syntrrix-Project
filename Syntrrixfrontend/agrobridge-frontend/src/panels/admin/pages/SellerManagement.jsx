import { useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Dialog,
  DialogContent,
  DialogTitle,
  Divider,
  Grid,
  IconButton,
  Stack,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Tooltip,
  Typography,
  Avatar,
  Button,
} from '@mui/material';
import RefreshIcon from '@mui/icons-material/Refresh';
import VisibilityIcon from '@mui/icons-material/Visibility';
import CloseIcon from '@mui/icons-material/Close';
import Swal from 'sweetalert2';
import { fetchSellers, updateSellerStatus } from '../../../api/sellers';

function SellerManagement() {
  const [sellers, setSellers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [updatingStatus, setUpdatingStatus] = useState({});
  const [viewModalOpen, setViewModalOpen] = useState(false);
  const [selectedSeller, setSelectedSeller] = useState(null);

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const sellersResponse = await fetchSellers();
      setSellers(sellersResponse.data || []);
    } catch (err) {
      setError(err.message || 'Failed to fetch sellers data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleStatusToggle = async (seller) => {
    const currentStatus = seller.status;
    const newStatus = currentStatus === 'active' ? 'inactive' : 'active';
    const action = newStatus === 'active' ? 'activate' : 'deactivate';

    const result = await Swal.fire({
      title: 'Confirm Status Change',
      text: `Are you sure you want to ${action} this user?`,
      icon: 'question',
      showCancelButton: true,
      confirmButtonColor: '#0ea5e9',
      cancelButtonColor: '#6b7280',
      confirmButtonText: 'OK',
      cancelButtonText: 'Cancel',
    });

    if (!result.isConfirmed) {
      return;
    }

    setUpdatingStatus((prev) => ({ ...prev, [seller.id]: true }));

    try {
      const response = await updateSellerStatus(seller.id, newStatus);

      if (response && response.success) {
        setSellers((prevSellers) =>
          prevSellers.map((s) =>
            s.id === seller.id ? { ...s, status: newStatus } : s
          )
        );

        await Swal.fire({
          icon: 'success',
          title: 'Status Updated',
          text: `Seller status has been ${action}d successfully.`,
          timer: 2000,
          showConfirmButton: false,
        });
      } else {
        throw new Error(response?.message || 'Failed to update seller status');
      }
    } catch (err) {
      await Swal.fire({
        icon: 'error',
        title: 'Update Failed',
        text: err.message || 'Failed to update seller status. Please try again.',
        confirmButtonColor: '#d32f2f',
      });
    } finally {
      setUpdatingStatus((prev) => {
        const newState = { ...prev };
        delete newState[seller.id];
        return newState;
      });
    }
  };

  const handleViewSeller = (seller) => {
    setSelectedSeller(seller);
    setViewModalOpen(true);
  };

  const handleCloseViewModal = () => {
    setViewModalOpen(false);
    setSelectedSeller(null);
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'active':
        return 'success';
      case 'inactive':
        return 'default';
      case 'pending':
        return 'warning';
      default:
        return 'default';
    }
  };

  const formatDate = (dateString) => {
    if (!dateString) return 'N/A';
    try {
      const date = new Date(dateString);
      return date.toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
      });
    } catch (error) {
      return 'N/A';
    }
  };

  const getInitials = (fullName) => {
    if (!fullName) return 'SE';
    const parts = fullName.split(' ').filter(Boolean);
    const [first = 'S', second = 'E'] = parts;
    return `${first[0] || 'S'}${(parts.length > 1 ? parts[parts.length - 1][0] : second[0]) || 'E'}`.toUpperCase();
  };

  const renderTable = (rows) => (
    <Table size="medium">
      <TableHead>
        <TableRow>
          <TableCell sx={{ fontWeight: 600, fontSize: '0.875rem', color: '#e5e7eb' }}>
            Seller
          </TableCell>
          <TableCell sx={{ fontWeight: 600, fontSize: '0.875rem', color: '#e5e7eb' }}>Email</TableCell>
          <TableCell sx={{ fontWeight: 600, fontSize: '0.875rem', color: '#e5e7eb' }}>Phone</TableCell>
          <TableCell sx={{ fontWeight: 600, fontSize: '0.875rem', color: '#e5e7eb' }}>Status</TableCell>
          <TableCell sx={{ fontWeight: 600, fontSize: '0.875rem', color: '#e5e7eb' }}>Action</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {rows.map((row) => (
          <TableRow
            key={row.id}
            sx={{
              '&:hover': {
                backgroundColor: 'rgba(34, 211, 238, 0.05)',
              },
            }}
          >
            <TableCell sx={{ color: '#e5e7eb' }}>
              <Typography variant="body2" fontWeight={500} sx={{ color: '#e5e7eb' }}>
                {row.full_name}
              </Typography>
            </TableCell>
            <TableCell sx={{ color: '#e5e7eb' }}>
              <Typography variant="body2" sx={{ color: '#9ca3af' }}>
                {row.email}
              </Typography>
            </TableCell>
            <TableCell sx={{ color: '#e5e7eb' }}>
              <Typography variant="body2" sx={{ color: '#9ca3af' }}>
                {row.phone}
              </Typography>
            </TableCell>
            <TableCell sx={{ color: '#e5e7eb' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                <Chip
                  label={row.status}
                  size="small"
                  sx={{
                    fontWeight: 500,
                    backgroundColor:
                      row.status === 'active'
                        ? '#10b981'
                        : row.status === 'pending'
                          ? '#f59e0b'
                          : '#6b7280',
                    color: '#fff',
                  }}
                />
                <Tooltip title={row.status === 'active' ? 'Deactivate seller' : 'Activate seller'}>
                  <Switch
                    checked={row.status === 'active'}
                    onChange={() => handleStatusToggle(row)}
                    disabled={updatingStatus[row.id]}
                    size="small"
                    color="primary"
                  />
                </Tooltip>
                {updatingStatus[row.id] && (
                  <CircularProgress size={16} sx={{ ml: 1 }} />
                )}
              </Box>
            </TableCell>
            <TableCell>
              <Tooltip title="View Seller Profile">
                <IconButton
                  onClick={() => handleViewSeller(row)}
                  size="small"
                  sx={{
                    color: '#22d3ee',
                    '&:hover': {
                      backgroundColor: 'rgba(34, 211, 238, 0.1)',
                    },
                  }}
                >
                  <VisibilityIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );

  const activeSellers = sellers.filter((seller) => seller.status === 'active');
  const inactiveSellers = sellers.filter((seller) => seller.status === 'inactive');

  return (
    <Box sx={{ width: '100%', height: '100%', p: { xs: 1.5, md: 3 }, backgroundColor: '#020617', minHeight: '100vh', color: '#e5e7eb' }}>
      {/* Header Section */}
      <Box mb={3}>
        <Stack direction="row" alignItems="center" justifyContent="space-between">
          <Box>
            <Typography variant="h4" fontWeight={700} gutterBottom sx={{ color: '#e5e7eb' }}>
              Seller Management
            </Typography>
          
          </Box>
          <Tooltip title="Refresh data">
            <span>
              <IconButton onClick={loadData} disabled={loading} sx={{ color: '#22d3ee' }}>
                <RefreshIcon />
              </IconButton>
            </span>
          </Tooltip>
        </Stack>
      </Box>

      {error && (
        <Box mb={3}>
          <Alert severity="error" onClose={() => setError('')} sx={{ backgroundColor: '#1e293b', color: '#e5e7eb' }}>
            {error}
          </Alert>
        </Box>
      )}

      {loading ? (
        <Stack alignItems="center" justifyContent="center" sx={{ minHeight: 400 }}>
          <CircularProgress sx={{ color: '#22d3ee' }} />
        </Stack>
      ) : (
        <Stack spacing={4}>
          {/* Active Sellers Container */}
          <Card
            sx={{
              borderRadius: 2,
              backgroundColor: '#0f172a',
              border: '1px solid rgba(148, 163, 184, 0.25)',
              boxShadow: '0 20px 45px rgba(15,23,42,0.85)',
              transition: 'all 0.2s ease',
              '&:hover': {
                boxShadow: '0 25px 50px rgba(15,23,42,0.9)',
                transform: 'translateY(-2px)',
              },
            }}
          >
            <CardContent sx={{ p: 3 }}>
              <Typography variant="h6" fontWeight={600} sx={{ mb: 3, color: '#e5e7eb' }}>
                Active Sellers ({activeSellers.length})
              </Typography>
              {activeSellers.length ? (
                <Box sx={{ overflowX: 'auto' }}>{renderTable(activeSellers)}</Box>
              ) : (
                <Typography sx={{ color: '#9ca3af', textAlign: 'center', py: 4 }}>
                  No active sellers found.
                </Typography>
              )}
            </CardContent>
          </Card>

          {/* Inactive Sellers Container */}
          <Card
            sx={{
              borderRadius: 2,
              backgroundColor: '#0f172a',
              border: '1px solid rgba(148, 163, 184, 0.25)',
              boxShadow: '0 20px 45px rgba(15,23,42,0.85)',
              transition: 'all 0.2s ease',
              '&:hover': {
                boxShadow: '0 25px 50px rgba(15,23,42,0.9)',
                transform: 'translateY(-2px)',
              },
            }}
          >
            <CardContent sx={{ p: 3 }}>
              <Typography variant="h6" fontWeight={600} sx={{ mb: 3, color: '#e5e7eb' }}>
                Inactive Sellers ({inactiveSellers.length})
              </Typography>
              {inactiveSellers.length ? (
                <Box sx={{ overflowX: 'auto' }}>{renderTable(inactiveSellers)}</Box>
              ) : (
                <Typography sx={{ color: '#9ca3af', textAlign: 'center', py: 4 }}>
                  No inactive sellers found.
                </Typography>
              )}
            </CardContent>
          </Card>
        </Stack>
      )}

      {/* Seller Profile View Modal */}
      <Dialog
        open={viewModalOpen}
        onClose={handleCloseViewModal}
        maxWidth="lg"
        fullWidth
        PaperProps={{
          sx: {
            backgroundColor: '#0f172a',
            color: '#e5e7eb',
            borderRadius: 2,
            border: '1px solid rgba(148, 163, 184, 0.25)',
          },
        }}
      >
        <DialogTitle
          sx={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            borderBottom: '1px solid rgba(148, 163, 184, 0.25)',
            pb: 2,
          }}
        >
          <Typography variant="h5" fontWeight={700} sx={{ color: '#e5e7eb' }}>
            Seller Profile
          </Typography>
          <IconButton
            onClick={handleCloseViewModal}
            sx={{
              color: '#9ca3af',
              '&:hover': {
                backgroundColor: 'rgba(148, 163, 184, 0.1)',
              },
            }}
          >
            <CloseIcon />
          </IconButton>
        </DialogTitle>
        <DialogContent sx={{ p: 3 }}>
          {selectedSeller && (
            <>
              {/* Profile Header Card */}
              <Card
                sx={{
                  backgroundColor: '#1e293b',
                  borderRadius: 2,
                  border: '1px solid rgba(148, 163, 184, 0.25)',
                  p: 3,
                  mb: 3,
                }}
              >
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 3, flexWrap: 'wrap' }}>
                  <Avatar
                    sx={{
                      width: 100,
                      height: 100,
                      bgcolor: '#22d3ee',
                      fontSize: '2.5rem',
                      fontWeight: 700,
                    }}
                  >
                    {getInitials(selectedSeller.full_name)}
                  </Avatar>
                  <Box sx={{ flex: 1, minWidth: 200 }}>
                    <Typography variant="h4" fontWeight={700} sx={{ color: '#e5e7eb', mb: 1 }}>
                      {selectedSeller.full_name || 'N/A'}
                    </Typography>
                    <Typography variant="body1" sx={{ color: '#9ca3af', mb: 1 }}>
                      {selectedSeller.email || 'N/A'}
                    </Typography>
                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mt: 2 }}>
                      <Chip
                        label={selectedSeller.status || 'N/A'}
                        color={getStatusColor(selectedSeller.status)}
                        sx={{
                          fontWeight: 600,
                          textTransform: 'capitalize',
                        }}
                      />
                      <Typography variant="body2" sx={{ color: '#9ca3af' }}>
                        {selectedSeller.role?.name || 'Seller'}
                      </Typography>
                    </Box>
                  </Box>
                </Box>
              </Card>

              {/* Profile Details */}
              <Grid container spacing={3}>
                {/* Personal Information */}
                <Grid item xs={12} md={6}>
                  <Card
                    sx={{
                      backgroundColor: '#1e293b',
                      borderRadius: 2,
                      border: '1px solid rgba(148, 163, 184, 0.25)',
                      p: 3,
                      height: '100%',
                    }}
                  >
                    <Typography variant="h6" fontWeight={600} sx={{ color: '#e5e7eb', mb: 2 }}>
                      Personal Information
                    </Typography>
                    <Divider sx={{ borderColor: 'rgba(148, 163, 184, 0.25)', mb: 2 }} />
                    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Full Name
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.full_name || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Email
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.email || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Phone
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.phone || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Status
                        </Typography>
                        <Box sx={{ mt: 0.5 }}>
                          <Chip
                            label={selectedSeller.status || 'N/A'}
                            color={getStatusColor(selectedSeller.status)}
                            size="small"
                            sx={{
                              fontWeight: 600,
                              textTransform: 'capitalize',
                            }}
                          />
                        </Box>
                      </Box>
                    </Box>
                  </Card>
                </Grid>

                {/* Business Information */}
                <Grid item xs={12} md={6}>
                  <Card
                    sx={{
                      backgroundColor: '#1e293b',
                      borderRadius: 2,
                      border: '1px solid rgba(148, 163, 184, 0.25)',
                      p: 3,
                      height: '100%',
                    }}
                  >
                    <Typography variant="h6" fontWeight={600} sx={{ color: '#e5e7eb', mb: 2 }}>
                      Business Information
                    </Typography>
                    <Divider sx={{ borderColor: 'rgba(148, 163, 184, 0.25)', mb: 2 }} />
                    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Company Name
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.company_name || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          GST Number
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.gst_number || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Address
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.address || 'N/A'}
                        </Typography>
                      </Box>
                    </Box>
                  </Card>
                </Grid>

                {/* Banking Information */}
                <Grid item xs={12} md={6}>
                  <Card
                    sx={{
                      backgroundColor: '#1e293b',
                      borderRadius: 2,
                      border: '1px solid rgba(148, 163, 184, 0.25)',
                      p: 3,
                      height: '100%',
                    }}
                  >
                    <Typography variant="h6" fontWeight={600} sx={{ color: '#e5e7eb', mb: 2 }}>
                      Banking Information
                    </Typography>
                    <Divider sx={{ borderColor: 'rgba(148, 163, 184, 0.25)', mb: 2 }} />
                    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Account Holder Name
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.meta?.account_holder_name || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Account Number
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.meta?.account_number || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          IFSC Code
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.meta?.ifsc_code || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Bank Name
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.meta?.bank_name || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          PAN Number
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.meta?.pan_number || 'N/A'}
                        </Typography>
                      </Box>
                    </Box>
                  </Card>
                </Grid>

                {/* Account Information */}
                <Grid item xs={12} md={6}>
                  <Card
                    sx={{
                      backgroundColor: '#1e293b',
                      borderRadius: 2,
                      border: '1px solid rgba(148, 163, 184, 0.25)',
                      p: 3,
                      height: '100%',
                    }}
                  >
                    <Typography variant="h6" fontWeight={600} sx={{ color: '#e5e7eb', mb: 2 }}>
                      Account Information
                    </Typography>
                    <Divider sx={{ borderColor: 'rgba(148, 163, 184, 0.25)', mb: 2 }} />
                    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          User ID
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.id || 'N/A'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Role
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {selectedSeller.role?.name || 'Seller'}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Account Created
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {formatDate(selectedSeller.created_at)}
                        </Typography>
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
                          Last Updated
                        </Typography>
                        <Typography variant="body1" sx={{ color: '#e5e7eb', mt: 0.5 }}>
                          {formatDate(selectedSeller.updated_at)}
                        </Typography>
                      </Box>
                    </Box>
                  </Card>
                </Grid>
              </Grid>
            </>
          )}
        </DialogContent>
      </Dialog>
    </Box>
  );
}

export default SellerManagement;


