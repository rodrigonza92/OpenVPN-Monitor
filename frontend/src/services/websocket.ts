import { WebSocketMessage } from '../types';
import { authService } from './auth';

// Use relative URL for Docker/network access (nginx proxy handles routing)
// Fallback to localhost for local development
const WS_URL = import.meta.env.VITE_WS_URL || '';


export class WebSocketService {
  private ws: WebSocket | null = null;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectDelay = 3000;
  private messageHandler: ((message: WebSocketMessage) => void) | null = null;
  private errorHandler: ((error: Event) => void) | null = null;
  private isConnecting = false;
  private isManuallyDisconnected = false;

  connect(): void {
    // Prevent duplicate connections
    if (this.ws && (this.ws.readyState === WebSocket.CONNECTING || this.ws.readyState === WebSocket.OPEN)) {
      if (import.meta.env.DEV) {
        console.debug('WebSocket already connected or connecting, skipping duplicate connection');
      }
      return;
    }

    if (this.isConnecting) {
      if (import.meta.env.DEV) {
        console.debug('WebSocket connection already in progress, skipping duplicate attempt');
      }
      return;
    }

    try {
      this.isConnecting = true;
      this.isManuallyDisconnected = false;

      // Small delay to ensure React hook is ready
      setTimeout(() => {
        const token = authService.getToken();

        const wsUrl = `${WS_URL}/ws/clients`;
        if (import.meta.env.DEV) {
          console.debug(`WebSocket URL: ${wsUrl}`);
        }

        // The session cookie travels with the handshake, so the connection is
        // always attempted; the bearer subprotocol is offered only when a
        // token exists in memory.
        this.ws = token
          ? new WebSocket(wsUrl, ['bearer', token])
          : new WebSocket(wsUrl);

        this.ws.onopen = () => {
          if (import.meta.env.DEV) {
            console.debug('WebSocket connected');
          }
          this.isConnecting = false;
          this.reconnectAttempts = 0;
          if (this.messageHandler) {
            this.messageHandler({ type: 'connected' } as any);
          }
        };

        this.ws.onmessage = (event) => {
          try {
            const message: WebSocketMessage = JSON.parse(event.data);
            if (this.messageHandler) {
              this.messageHandler(message);
            }
          } catch (error) {
            console.error('Error parsing WebSocket message:', error);
          }
        };

        this.ws.onerror = (error) => {
          console.error('WebSocket error:', error);
          this.isConnecting = false;
          if (this.errorHandler) {
            this.errorHandler(error);
          }
        };

        this.ws.onclose = () => {
          if (import.meta.env.DEV) {
            console.debug('WebSocket disconnected');
          }
          this.isConnecting = false;
          this.attemptReconnect();
        };
      }, 100);
    } catch (error) {
      console.error('Error creating WebSocket connection:', error);
      this.isConnecting = false;
      this.attemptReconnect();
    }
  }

  private attemptReconnect(): void {
    // Don't reconnect if manually disconnected
    if (this.isManuallyDisconnected) {
      if (import.meta.env.DEV) {
        console.debug('WebSocket was manually disconnected, not reconnecting');
      }
      return;
    }

    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      if (import.meta.env.DEV) {
        console.debug(`Attempting to reconnect (${this.reconnectAttempts}/${this.maxReconnectAttempts})...`);
      }
      setTimeout(() => {
        this.connect();
      }, this.reconnectDelay);
    } else {
      console.error('Max reconnection attempts reached');
    }
  }

  onMessage(handler: (message: WebSocketMessage) => void): void {
    this.messageHandler = handler;
  }

  onError(handler: (error: Event) => void): void {
    this.errorHandler = handler;
  }

  disconnect(): void {
    this.isManuallyDisconnected = true;
    this.isConnecting = false;
    this.reconnectAttempts = 0;
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}

// Singleton instance
export const websocketService = new WebSocketService();
