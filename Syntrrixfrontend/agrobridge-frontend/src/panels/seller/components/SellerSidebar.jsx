import AssessmentIcon from '@mui/icons-material/Assessment';
import InventoryIcon from '@mui/icons-material/Inventory2';
import LocalShippingIcon from '@mui/icons-material/LocalShipping';
import ShoppingCartIcon from '@mui/icons-material/ShoppingCart';
import PaymentIcon from '@mui/icons-material/Payment';
import LogoutIcon from '@mui/icons-material/Logout';
import CategoryIcon from '@mui/icons-material/Category';
import ReceiptIcon from '@mui/icons-material/Receipt';
import SettingsIcon from '@mui/icons-material/Settings';
import PersonIcon from '@mui/icons-material/Person';
import WhatsAppIcon from '@mui/icons-material/WhatsApp';
import HistoryIcon from '@mui/icons-material/History';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import AddBoxIcon from '@mui/icons-material/AddBox';
import ListAltIcon from '@mui/icons-material/ListAlt';
import SmartToyIcon from '@mui/icons-material/SmartToy';
import {
  Avatar,
  Box,
  Chip,
  Divider,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Toolbar,
  Tooltip,
  Typography,
  useMediaQuery,
  useTheme,
  alpha,
} from '@mui/material';
import PropTypes from 'prop-types';
import { NavLink, useNavigate } from 'react-router-dom';
import { useSidebar } from '../../../context/SidebarContext';
import { useAuth } from '../../../context/AuthContext';

const navSections = [
  {
    title: null,
    items: [
      { label: 'Dashboard', to: '/seller/dashboard', icon: <AssessmentIcon /> }
      
    ],
  },
  {
    title: 'Supplier',
    items: [
      { label: 'Manage Supplier’s', to: '/seller/suppliers', icon: <PersonIcon /> },
      // { label: 'New Purchase', to: '/seller/purchases/new', icon: <ShoppingCartIcon /> },
      { label: 'Manage Purchase', to: '/seller/purchases/history', icon: <HistoryIcon /> },
      // { label: 'Supplier Payment', to: '/seller/payments', icon: <PaymentIcon /> },
      { label: 'Outstanding', to: '/seller/outstanding', icon: <ReceiptIcon /> },
    ],
  },
  {
    title: 'Product',
    items: [
      // { label: 'Product Mgmt', to: '/seller/products/add', icon: <AddBoxIcon /> },
      { label: 'Product List', to: '/seller/products/list', icon: <ListAltIcon /> },
      { label: 'Categories', to: '/seller/categories', icon: <CategoryIcon /> },
      // { label: 'Stock In', to: '/seller/stock-in', icon: <InventoryIcon /> },
      // { label: 'Stock Out', to: '/seller/stock-out', icon: <LocalShippingIcon /> },
      
    ],
  },
  {
    title: 'Customer',
    items: [
      { label: 'Add Customer', to: '/seller/customers', icon: <PersonIcon /> },
      // { label: 'Customer Purchase / Sell', to: '/seller/billing', icon: <ShoppingCartIcon /> },
      { label: 'Customer Purchase History', to: '/seller/customers/purchase', icon: <HistoryIcon /> },
      // { label: 'Customer Payment', to: '/seller/customers/payment', icon: <PaymentIcon /> },
      { label: 'Customer Outstanding', to: '/seller/customers/outstanding', icon: <ReceiptIcon /> },
    ],
  },
  {
    title: 'Chatbot',

    items: [
      
      { label: 'Chatbot', to: '/seller/chatbot', icon: <SmartToyIcon /> },
    ],
    
    
  },
  {
    title: 'WhatsApp',

    items: [
      { label: 'WhatsApp Automation', to: '/seller/whatsapp', icon: <WhatsAppIcon /> },
    ],
    
    
  },
  {
    title: 'Reports & Settings',
    items: [
      { label: 'Reports', to: '/seller/reports', icon: <AssessmentIcon /> },
      // { label: 'Bot', to: '/seller/reports/bot', icon: <SmartToyIcon /> },
      { label: 'Settings', to: '/seller/settings', icon: <SettingsIcon /> },
    ],
  },
];

function SellerSidebar({ drawerWidth }) {
  const { isSidebarOpen, toggleSidebar, isCollapsed, toggleCollapse } = useSidebar();
  const { logout } = useAuth();
  const navigate = useNavigate();
  const theme = useTheme();
  const isDesktop = useMediaQuery(theme.breakpoints.up('md'));
  const collapsedWidth = 64;
  const actualWidth = isCollapsed ? collapsedWidth : drawerWidth;

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const drawerContent = (
    <Box
      sx={{
        display: 'flex',
        flexDirection: 'column',
        height: '100%',
        backgroundColor: '#0b1624',
        color: '#e5e7eb',
      }}
    >
      <Toolbar
        sx={{
          backgroundColor: '#0f1f33',
          color: '#e5e7eb',
          minHeight: '80px !important',
          justifyContent: 'space-between',
          px: isCollapsed ? 1 : 2,
        }}
      >
        {!isCollapsed && (
          <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1, width: '100%', py: 1 }}>
            <Box
              component="img"
              src="/biznex-logo.png"
              alt="Biznex Logo"
              onClick={() => navigate('/seller/dashboard')}
              sx={{
                maxWidth: '160px',
                width: 'auto',
                height: 'auto',
                maxHeight: '80px',
                objectFit: 'contain',
                display: 'block',
                cursor: 'pointer',
                '&:hover': {
                  opacity: 0.8,
                },
              }}
            />
            <Typography variant="caption" sx={{ opacity: 0.9, textAlign: 'center', fontSize: '0.7rem' }}>
              The Intelligent Business Matrix
            </Typography>
          </Box>
        )}
        {isCollapsed && (
          <Box
            component="img"
            src="/biznex-logo.png"
            alt="Biznex Logo"
            onClick={() => navigate('/seller/dashboard')}
            sx={{
              maxWidth: '50px',
              width: 'auto',
              height: 'auto',
              maxHeight: '50px',
              objectFit: 'contain',
              display: 'block',
              mx: 'auto',
              cursor: 'pointer',
              '&:hover': {
                opacity: 0.8,
              },
            }}
          />
        )}
        {isDesktop && (
          <IconButton
            onClick={toggleCollapse}
            sx={{
                color: '#cbd5e1',
              position: 'absolute',
              right: 8,
              top: 16,
              '&:hover': {
                  backgroundColor: alpha('#22d3ee', 0.15),
              },
            }}
          >
            {isCollapsed ? <ChevronRightIcon /> : <ChevronLeftIcon />}
          </IconButton>
        )}
      </Toolbar>

      <Divider sx={{ borderColor: 'rgba(255,255,255,0.08)' }} />

      <Box
                sx={{
          flexGrow: 1,
          overflowY: 'auto',
          py: 1,
          scrollbarWidth: 'none', // Firefox
          '&::-webkit-scrollbar': { display: 'none' }, // Chrome/Safari
          msOverflowStyle: 'none', // IE/Edge
        }}
      >
        <List sx={{ px: 0.5 }}>
          {navSections.map((section) => (
            <Box key={section.title || 'root'} sx={{ mb: 1 }}>
              {!isCollapsed && section.title && (
            <Typography
              variant="caption"
              sx={{
                    px: 2,
                py: 1,
                    color: '#9ca3af',
                    fontWeight: 700,
                textTransform: 'uppercase',
                letterSpacing: 1,
                fontSize: '0.7rem',
              }}
            >
                  {section.title}
            </Typography>
          )}
              {section.items.map((item) => (
            <Tooltip key={item.to} title={isCollapsed ? item.label : ''} placement="right">
              <ListItemButton
                component={NavLink}
                to={item.to}
                end={item.to === '/seller/customers' || item.to === '/seller/whatsapp'}
                onClick={() => {
                  if (!isDesktop) toggleSidebar();
                }}
                sx={{
                  mx: 1,
                      mb: 0.3,
                  borderRadius: 2,
                  justifyContent: isCollapsed ? 'center' : 'flex-start',
                      minHeight: 42,
                  '&:hover': {
                        backgroundColor: alpha('#22d3ee', 0.1),
                  },
                  '&.active': {
                        backgroundColor: alpha('#22d3ee', 0.18),
                        borderLeft: `4px solid #22d3ee`,
                        '& .MuiListItemIcon-root': {
                          color: '#22d3ee',
                        },
                        '& .MuiListItemText-primary': {
                          fontWeight: 600,
                          color: '#22d3ee',
                        },
                  },
                }}
              >
                <ListItemIcon
                  sx={{
                    minWidth: isCollapsed ? 0 : 40,
                    justifyContent: 'center',
                        color: '#9ca3af',
                  }}
                >
                  {item.icon}
                </ListItemIcon>
                {!isCollapsed && (
                  <ListItemText
                    primary={item.label}
                    primaryTypographyProps={{
                      fontSize: '0.95rem',
                          color: '#e5e7eb',
                    }}
                  />
                )}
              </ListItemButton>
            </Tooltip>
              ))}
            </Box>
          ))}
        </List>
      </Box>

      <Divider sx={{ borderColor: 'rgba(255,255,255,0.08)' }} />

      <Box sx={{ p: isCollapsed ? 1 : 2 }}>
        <Tooltip title={isCollapsed ? 'Logout' : ''} placement="right">
          <ListItemButton
            onClick={handleLogout}
            sx={{
              borderRadius: 2,
              backgroundColor: alpha('#ef4444', 0.12),
              justifyContent: isCollapsed ? 'center' : 'flex-start',
              minHeight: 48,
              '&:hover': {
                backgroundColor: alpha('#ef4444', 0.2),
              },
            }}
          >
            <ListItemIcon sx={{ minWidth: isCollapsed ? 0 : 40, justifyContent: 'center', color: '#f87171' }}>
              <LogoutIcon />
            </ListItemIcon>
            {!isCollapsed && (
              <ListItemText
                primary="Logout"
                primaryTypographyProps={{
                  fontWeight: 600,
                  color: '#fca5a5',
                }}
              />
            )}
          </ListItemButton>
        </Tooltip>
        {!isCollapsed && (
          <Box sx={{ mt: 2, px: 0.5 }}>
            <Typography variant="caption" sx={{ color: '#9ca3af', fontWeight: 600 }}>
              Sync OK
            </Typography>
          </Box>
        )}
      </Box>
    </Box>
  );

  return (
    <Box component="nav" sx={{ width: { md: actualWidth }, flexShrink: { md: 0 }, transition: 'width 0.3s ease' }}>
      <Drawer
        variant="temporary"
        open={isSidebarOpen}
        onClose={toggleSidebar}
        ModalProps={{ keepMounted: true }}
        sx={{
          display: { xs: 'block', md: 'none' },
          '& .MuiDrawer-paper': {
            boxSizing: 'border-box',
            width: drawerWidth,
            borderRight: `1px solid rgba(255,255,255,0.08)`,
            backgroundColor: '#0b1624',
          },
        }}
      >
        {drawerContent}
      </Drawer>
      <Drawer
        variant="permanent"
        open
        sx={{
          display: { xs: 'none', md: 'block' },
          '& .MuiDrawer-paper': {
            boxSizing: 'border-box',
            width: actualWidth,
            borderRight: `1px solid rgba(255,255,255,0.08)`,
            transition: 'width 0.3s ease',
            overflowX: 'hidden',
            backgroundColor: '#0b1624',
          },
        }}
      >
        {drawerContent}
      </Drawer>
    </Box>
  );
}

SellerSidebar.propTypes = {
  drawerWidth: PropTypes.number.isRequired,
};

export default SellerSidebar;



