/**
 * Material-UI Theme Configuration
 * 
 * This is the main theme file that exports the complete Material-UI theme
 * with our corporate color palette and component overrides.
 */

import { createTheme, type Theme } from '@mui/material/styles';
import { palette } from './palette';
import { DIVIDER, BACKGROUND } from './colors';

/**
 * Component Overrides
 * 
 * These overrides customize specific Material-UI components to match
 * our corporate design language.
 */
const components = {
  // Button component overrides
  MuiButton: {
    styleOverrides: {
      root: {
        textTransform: 'none', // Don't uppercase button text
        borderRadius: 8,
        fontWeight: 500,
      },
      contained: {
        boxShadow: 'none',
        '&:hover': {
          boxShadow: '0 2px 8px rgba(0, 0, 0, 0.15)',
        },
      },
    },
  },

  // Card component overrides
  MuiCard: {
    styleOverrides: {
      root: {
        borderRadius: 12,
        boxShadow: '0 2px 8px rgba(0, 0, 0, 0.08)',
        border: `1px solid ${DIVIDER}`,
      },
    },
  },

  // Paper component overrides
  MuiPaper: {
    styleOverrides: {
      root: {
        borderRadius: 12,
        boxShadow: '0 2px 8px rgba(0, 0, 0, 0.08)',
      },
    },
  },

  // TableHead component overrides
  MuiTableHead: {
    styleOverrides: {
      root: {
        backgroundColor: BACKGROUND.DEFAULT,
      },
    },
  },

  // TableCell component overrides
  MuiTableCell: {
    styleOverrides: {
      root: {
        borderColor: DIVIDER,
        padding: '12px 16px',
      },
      head: {
        fontWeight: 600,
        color: palette.text.primary,
      },
    },
  },

  // TableRow component overrides
  MuiTableRow: {
    styleOverrides: {
      root: {
        '&:hover': {
          backgroundColor: `${BACKGROUND.DEFAULT} !important`,
        },
      },
    },
  },

  // Chip component overrides
  MuiChip: {
    styleOverrides: {
      root: {
        borderRadius: 16,
        fontWeight: 500,
      },
    },
  },

  // TextField component overrides
  MuiTextField: {
    styleOverrides: {
      root: {
        '& .MuiOutlinedInput-root': {
          borderRadius: 8,
        },
      },
    },
  },

  // Alert component overrides
  MuiAlert: {
    styleOverrides: {
      root: {
        borderRadius: 8,
      },
      standardSuccess: {
        backgroundColor: palette.success.main,
        color: palette.success.contrastText,
      },
      standardError: {
        backgroundColor: palette.error.main,
        color: palette.error.contrastText,
      },
      standardWarning: {
        backgroundColor: palette.warning.main,
        color: palette.warning.contrastText,
      },
      standardInfo: {
        backgroundColor: palette.info.main,
        color: palette.info.contrastText,
      },
    },
  },

  // Dialog component overrides
  MuiDialog: {
    styleOverrides: {
      paper: {
        borderRadius: 16,
      },
    },
  },

  // Tabs component overrides
  MuiTabs: {
    styleOverrides: {
      root: {
        minHeight: 48,
      },
      indicator: {
        height: 3,
        borderRadius: '3px 3px 0 0',
      },
    },
  },

  // Tab component overrides
  MuiTab: {
    styleOverrides: {
      root: {
        minHeight: 48,
        textTransform: 'none',
        fontWeight: 500,
        '&.Mui-selected': {
          fontWeight: 600,
        },
      },
    },
  },
};

/**
 * Typography Configuration
 * 
 * Custom typography settings for the application.
 */
const typography = {
  fontFamily: [
    '-apple-system',
    'BlinkMacSystemFont',
    '"Segoe UI"',
    'Roboto',
    '"Helvetica Neue"',
    'Arial',
    'sans-serif',
  ].join(','),
  h1: {
    fontSize: '2.5rem',
    fontWeight: 600,
  },
  h2: {
    fontSize: '2rem',
    fontWeight: 600,
  },
  h3: {
    fontSize: '1.75rem',
    fontWeight: 600,
  },
  h4: {
    fontSize: '1.5rem',
    fontWeight: 600,
  },
  h5: {
    fontSize: '1.25rem',
    fontWeight: 600,
  },
  h6: {
    fontSize: '1rem',
    fontWeight: 600,
  },
  body1: {
    fontSize: '1rem',
  },
  body2: {
    fontSize: '0.875rem',
  },
  button: {
    textTransform: 'none',
    fontWeight: 500,
  },
};

/**
 * Complete Material-UI Theme
 * 
 * This is the complete theme object that will be used throughout
 * the application. It includes our corporate color palette,
 * typography settings, and component overrides.
 */
export const theme: Theme = createTheme({
  palette,
  typography,
  components,
  shape: {
    borderRadius: 8,
  },
  spacing: 8,
});
