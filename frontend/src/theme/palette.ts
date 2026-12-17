/**
 * Material-UI Palette Configuration
 * 
 * This file maps the corporate color palette to Material-UI's palette structure.
 * It defines all color properties that Material-UI components use.
 */

import {
  PRIMARY,
  SECONDARY,
  ERROR,
  WARNING,
  SUCCESS,
  INFO,
  BACKGROUND,
  TEXT,
  DIVIDER,
} from './colors';

/**
 * Material-UI Palette Configuration
 * 
 * This object follows Material-UI's palette structure and maps our corporate
 * colors to the appropriate properties.
 */
export const palette = {
  mode: 'light' as const,

  // Primary color - Blue Corporate
  primary: {
    main: PRIMARY.MAIN,
    light: PRIMARY.LIGHT,
    dark: PRIMARY.DARK,
    contrastText: PRIMARY.CONTRAST_TEXT,
  },

  // Secondary color - Green Corporate (Accent)
  secondary: {
    main: SECONDARY.MAIN,
    light: SECONDARY.LIGHT,
    dark: SECONDARY.DARK,
    contrastText: SECONDARY.CONTRAST_TEXT,
  },

  // Error color - Red
  error: {
    main: ERROR.MAIN,
    light: ERROR.LIGHT,
    dark: ERROR.DARK,
    contrastText: ERROR.CONTRAST_TEXT,
  },

  // Warning color - Amber
  warning: {
    main: WARNING.MAIN,
    light: WARNING.LIGHT,
    dark: WARNING.DARK,
    contrastText: WARNING.CONTRAST_TEXT,
  },

  // Success color - Green Soft
  success: {
    main: SUCCESS.MAIN,
    light: SUCCESS.LIGHT,
    dark: SUCCESS.DARK,
    contrastText: SUCCESS.CONTRAST_TEXT,
  },

  // Info color - Blue (same as primary for consistency)
  info: {
    main: INFO.MAIN,
    light: INFO.LIGHT,
    dark: INFO.DARK,
    contrastText: INFO.CONTRAST_TEXT,
  },

  // Background colors
  background: {
    default: BACKGROUND.DEFAULT,
    paper: BACKGROUND.PAPER,
  },

  // Text colors
  text: {
    primary: TEXT.PRIMARY,
    secondary: TEXT.SECONDARY,
    disabled: TEXT.DISABLED,
  },

  // Divider and border colors
  divider: DIVIDER,

  // Action colors (for interactive elements)
  action: {
    active: PRIMARY.MAIN,
    hover: PRIMARY.LIGHT,
    hoverOpacity: 0.08,
    selected: PRIMARY.DARK,
    selectedOpacity: 0.16,
    disabled: TEXT.DISABLED,
    disabledBackground: BACKGROUND.DEFAULT,
    disabledOpacity: 0.38,
    focus: PRIMARY.MAIN,
    focusOpacity: 0.12,
    activatedOpacity: 0.12,
  },

  // Common colors (used by some components)
  common: {
    black: '#000000',
    white: '#FFFFFF',
  },
};
