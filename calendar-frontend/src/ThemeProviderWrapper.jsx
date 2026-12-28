// src/ThemeProviderWrapper.jsx  (same public API as before: default provider, useColorMode, ThemeToggleButton)
import React, { useEffect, useMemo, useState } from 'react';
import { ThemeProvider, createTheme, CssBaseline, IconButton, Tooltip } from '@mui/material';
import Brightness4 from '@mui/icons-material/Brightness4';
import Brightness7 from '@mui/icons-material/Brightness7';
import { ColorModeContext, useColorMode } from './colorMode';

const FONT = "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";

export default function ThemeProviderWrapper({ children }) {
  // Saved preference ('themeMode' key kept from v1). The terminal look defaults to dark.
  const [mode, setMode] = useState(() => { try { return localStorage.getItem('themeMode') || 'dark'; } catch { return 'dark'; } });

  const colorMode = useMemo(() => ({
    mode,
    toggleColorMode: () => setMode((prev) => {
      const next = prev === 'light' ? 'dark' : 'light';
      try { localStorage.setItem('themeMode', next); } catch { /* private mode */ }
      return next;
    }),
  }), [mode]);

  useEffect(() => { document.documentElement.setAttribute('data-theme', mode); }, [mode]);

  const theme = useMemo(() => createTheme({
    palette: {
      mode,
      primary: { main: mode === 'dark' ? '#ffb020' : '#b86e00' },
      success: { main: mode === 'dark' ? '#19c37d' : '#0a8f57' },
      error: { main: mode === 'dark' ? '#f0454f' : '#d1232f' },
      background: mode === 'dark' ? { default: '#090c12', paper: '#111722' } : { default: '#eef1f6', paper: '#ffffff' },
    },
    typography: { fontFamily: FONT, fontSize: 13 },
    shape: { borderRadius: 8 },
  }), [mode]);

  return (
    <ColorModeContext.Provider value={colorMode}>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        {children}
      </ThemeProvider>
    </ColorModeContext.Provider>
  );
}

// Theme toggle (kept for backwards compatibility; the new top bar uses the inline variant).
export function ThemeToggleButton({ floating = true }) {
  const { mode, toggleColorMode } = useColorMode();
  const title = mode === 'light' ? 'Switch to Dark Theme' : 'Switch to Light Theme';
  return (
    <Tooltip key={mode} title={title} arrow placement={floating ? 'left' : 'bottom'}>
      <IconButton
        aria-label={title}
        sx={floating ? { position: 'fixed', top: 16, right: 16, zIndex: 1500, bgcolor: 'background.paper', boxShadow: 3 } : {}}
        color="inherit" size="small" onClick={toggleColorMode}
      >
        {mode === 'dark' ? <Brightness7 fontSize="small" /> : <Brightness4 fontSize="small" />}
      </IconButton>
    </Tooltip>
  );
}
