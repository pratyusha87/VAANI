// Separate loopback ports keep automated rehearsals away from an active customer session.
import { createServer } from 'vite';

const server = await createServer({
  root: 'frontend',
  server: {
    host: '127.0.0.1',
    port: 15173,
    strictPort: true,
    hmr: false,
    proxy: { '/api': { target: 'http://127.0.0.1:18000' } },
  },
});
await server.listen();
