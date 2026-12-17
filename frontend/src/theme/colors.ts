/**
 * Corporate Color Palette for OpenVPN Monitor Web
 * 
 * This file defines the corporate color palette that will be used
 * throughout the application. All colors are defined as constants
 * for easy maintenance and consistency.
 */

// Primary Colors (Blue Corporate)
export const PRIMARY = {
  MAIN: '#1A5FA8',      // Azul corporativo - Main primary color
  LIGHT: '#4A85D0',     // Lighter shade for hover states
  DARK: '#134A85',      // Darker shade for active states
  CONTRAST_TEXT: '#FFFFFF', // White text on primary background
};

// Secondary/Accent Colors (Green Corporate)
export const SECONDARY = {
  MAIN: '#6AAC2A',      // Verde corporativo - Accent color
  LIGHT: '#8BC455',     // Lighter shade for hover states
  DARK: '#4F8A1A',      // Darker shade for active states
  CONTRAST_TEXT: '#FFFFFF', // White text on secondary background
};

// Error Colors (Red)
export const ERROR = {
  MAIN: '#D94F4F',      // Rojo estándar - Error messages
  LIGHT: '#E57373',     // Lighter shade for hover states
  DARK: '#C62828',      // Darker shade for active states
  CONTRAST_TEXT: '#FFFFFF', // White text on error background
};

// Warning Colors (Amber)
export const WARNING = {
  MAIN: '#E8A020',      // Amarillo ámbar - Warning messages
  LIGHT: '#FFB74D',     // Lighter shade for hover states
  DARK: '#F57C00',      // Darker shade for active states
  CONTRAST_TEXT: '#FFFFFF', // White text on warning background
};

// Success Colors (Green Soft)
export const SUCCESS = {
  MAIN: '#2E9E5B',      // Verde suave - Success messages
  LIGHT: '#4CAF50',     // Lighter shade for hover states
  DARK: '#388E3C',      // Darker shade for active states
  CONTRAST_TEXT: '#FFFFFF', // White text on success background
};

// Info Colors (Blue - for informational content)
export const INFO = {
  MAIN: '#1A5FA8',      // Same as primary for consistency
  LIGHT: '#4A85D0',     // Lighter shade for hover states
  DARK: '#134A85',      // Darker shade for active states
  CONTRAST_TEXT: '#FFFFFF', // White text on info background
};

// Background Colors
export const BACKGROUND = {
  DEFAULT: '#F4F6F9',   // Gris muy claro - Main background
  PAPER: '#FFFFFF',     // Blanco - Card/paper backgrounds
};

// Text Colors
export const TEXT = {
  PRIMARY: '#1E2A38',   // Gris oscuro - Main text
  SECONDARY: '#5A6A7A', // Gris medio - Secondary text
  DISABLED: '#B0BEC5',  // Disabled text color
};

// Border/Divider Colors
export const DIVIDER = '#D0D8E4'; // Gris claro - Borders and dividers

// Status Colors for Connection States
export const STATUS = {
  NORMAL: '#FFFFFF',    // White - Normal connection state
  WARNING: '#FFF9C4',   // Light yellow - Warning connection state (>12h)
  DANGER: '#FFCDD2',    // Light red - Danger connection state (>24h)
};

// Export all colors as a single object for convenience
export const COLORS = {
  primary: PRIMARY,
  secondary: SECONDARY,
  error: ERROR,
  warning: WARNING,
  success: SUCCESS,
  info: INFO,
  background: BACKGROUND,
  text: TEXT,
  divider: DIVIDER,
  status: STATUS,
};
