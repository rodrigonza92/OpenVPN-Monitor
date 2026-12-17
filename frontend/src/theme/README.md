# Theme Configuration - OpenVPN Monitor Web

## 📋 Overview

This directory contains the centralized theme configuration for the OpenVPN Monitor Web application. The theme implements the corporate color palette and provides consistent styling across all Material-UI components.

## 📁 File Structure

```
src/theme/
├── index.ts      # Main theme export with component overrides
├── palette.ts    # Material-UI palette configuration
├── colors.ts     # Corporate color definitions
└── README.md     # This file
```

## 🎨 Corporate Color Palette

### Primary Colors (Blue Corporate)
- **Main**: `#1A5FA8` - Primary brand color for buttons, links, and active elements
- **Light**: `#4A85D0` - Hover states
- **Dark**: `#134A85` - Active/pressed states

### Secondary Colors (Green Corporate)
- **Main**: `#6AAC2A` - Accent color for success states and positive actions
- **Light**: `#8BC455` - Hover states
- **Dark**: `#4F8A1A` - Active/pressed states

### Status Colors
- **Error**: `#D94F4F` - Error messages and destructive actions
- **Warning**: `#E8A020` - Warning messages and alerts
- **Success**: `#2E9E5B` - Success messages and confirmations
- **Info**: `#1A5FA8` - Informational messages

### Background & Text
- **Background Default**: `#F4F6F9` - Main application background
- **Background Paper**: `#FFFFFF` - Card and panel backgrounds
- **Text Primary**: `#1E2A38` - Main text color
- **Text Secondary**: `#5A6A7A` - Secondary text and descriptions
- **Divider**: `#D0D8E4` - Borders and separators

### Connection Status Colors
- **Normal**: `#FFFFFF` - Normal connection state
- **Warning**: `#FFF9C4` - Warning state (>12 hours)
- **Danger**: `#FFCDD2` - Danger state (>24 hours)

## 🔧 Usage

### Importing the Theme

```typescript
import { theme } from './theme';
import { ThemeProvider } from '@mui/material';

// In your main.tsx or App.tsx
<ThemeProvider theme={theme}>
  <CssBaseline />
  <App />
</ThemeProvider>
```

### Using Theme Colors in Components

```typescript
import { useTheme } from '@mui/material/styles';

function MyComponent() {
  const theme = useTheme();
  
  return (
    <Box sx={{ color: theme.palette.primary.main }}>
      Primary color text
    </Box>
  );
}
```

### Using Color Constants Directly

```typescript
import { PRIMARY, SECONDARY, ERROR, WARNING, SUCCESS } from './theme/colors';

function MyComponent() {
  return (
    <Box sx={{ backgroundColor: PRIMARY.MAIN }}>
      Content
    </Box>
  );
}
```

## 🎯 Component Overrides

The theme includes custom overrides for the following Material-UI components:

### Buttons
- No text transformation (keeps original case)
- Rounded corners (8px)
- Custom shadows on hover

### Cards & Paper
- Rounded corners (12px)
- Subtle shadows
- Border with corporate divider color

### Tables
- Custom header background
- Hover effects on rows
- Custom cell padding and borders

### Chips
- Rounded pill shape (16px)
- Medium font weight

### Alerts
- Custom background colors matching corporate palette
- Rounded corners (8px)

### Dialogs
- Rounded corners (16px)

### Tabs
- Custom indicator styling
- No text transformation
- Font weight changes on selection

## 🚀 Adding New Colors

To add new colors to the theme:

1. **Define the color** in `colors.ts`:
```typescript
export const MY_COLOR = {
  MAIN: '#HEX',
  LIGHT: '#HEX',
  DARK: '#HEX',
  CONTRAST_TEXT: '#HEX',
};
```

2. **Add to palette** in `palette.ts`:
```typescript
import { MY_COLOR } from './colors';

export const palette = {
  // ... existing colors
  myColor: {
    main: MY_COLOR.MAIN,
    light: MY_COLOR.LIGHT,
    dark: MY_COLOR.DARK,
    contrastText: MY_COLOR.CONTRAST_TEXT,
  },
};
```

3. **Use in components**:
```typescript
<Button color="myColor">My Button</Button>
```

## 🔄 Updating Existing Colors

To update existing colors:

1. Modify the HEX value in `colors.ts`
2. The change will automatically propagate to all components using the theme
3. No need to modify individual components

## 📐 Customizing Component Styles

To add or modify component overrides:

1. Edit `components` object in `index.ts`
2. Follow Material-UI's component override structure
3. Use theme colors for consistency

Example:
```typescript
const components = {
  MuiButton: {
    styleOverrides: {
      root: {
        // Custom styles here
      },
    },
  },
};
```

## ✅ Best Practices

1. **Always use theme colors** instead of hardcoding colors
2. **Use semantic color names** (primary, secondary, error, warning, success)
3. **Maintain contrast ratios** for accessibility (WCAG AA or AAA)
4. **Test color combinations** in different contexts
5. **Document custom color usage** for future maintainers

## 🧪 Testing

When making theme changes:

1. Test in light mode (current implementation)
2. Verify contrast ratios for text and backgrounds
3. Check hover and active states
4. Test all components that use the theme
5. Verify consistency across the application

## 📚 Resources

- [Material-UI Theming Documentation](https://mui.com/material-ui/customization/theming/)
- [Material-UI Palette Documentation](https://mui.com/material-ui/customization/palette/)
- [Color Contrast Checker](https://webaim.org/resources/contrastchecker/)
- [WCAG Color Contrast Guidelines](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html)

## 📝 Notes

- The theme is currently configured for light mode only
- Dark mode support can be added in the future by extending the theme
- All colors are defined as constants for easy maintenance
- Component overrides are centralized in the theme for consistency
