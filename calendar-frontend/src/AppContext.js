import { createContext } from 'react';
export const AppContext = createContext({ tz: 'local', setTz: () => {}, refreshTick: 0, bump: () => {} });
