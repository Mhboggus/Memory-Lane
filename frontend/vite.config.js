export default {
  server: {
    proxy: {
      '/join': 'http://localhost:8000',
      '/state': 'http://localhost:8000',
      '/start-game': 'http://localhost:8000',
      '/start-round': 'http://localhost:8000',
      '/submit-card': 'http://localhost:8000',
      '/redeal': 'http://localhost:8000',
      '/select-winner': 'http://localhost:8000',
      '/cards': {
        target: 'http://localhost:8000',
        changeOrigin: true
      },
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true
      },
      '/config.json': 'http://localhost:8000'
    }
  }
};