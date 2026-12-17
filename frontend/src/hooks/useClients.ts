import { useState, useEffect, useRef } from 'react';
import { StatusResponse } from '../types';
import apiService from '../services/api';
import { websocketService } from '../services/websocket';

export function useClients(enabled: boolean) {
  const [data, setData] = useState<StatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const isConnected = useRef(false);

  useEffect(() => {
    // If the user is not authenticated yet, don't attempt to fetch data or open a WebSocket.
    if (!enabled) {
      setLoading(false);
      setError(null);
      if (isConnected.current) {
        websocketService.disconnect();
        isConnected.current = false;
      }
      return;
    }

    // Prevent multiple WebSocket connections
    if (isConnected.current) {
      return;
    }

    // Initial data fetch
    const fetchData = async () => {
      try {
        setLoading(true);
        const status = await apiService.getStatus();
        setData(status);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to fetch data');
      } finally {
        setLoading(false);
      }
    };

    fetchData();

    // Setup WebSocket for real-time updates
    websocketService.onMessage((message) => {
      if (message.type === 'update' && message.data) {
        setData(message.data);
        setError(null);
        setLoading(false);
      } else if (message.type === 'error') {
        setError(message.message || 'WebSocket error');
      }
    });

    websocketService.onError(() => {
      setError('WebSocket connection error');
    });

    // Connect to WebSocket
    websocketService.connect();
    isConnected.current = true;

    // Cleanup on unmount or when disabled
    return () => {
      isConnected.current = false;
      websocketService.disconnect();
    };
  }, [enabled]);

  const refetch = async () => {
    try {
      setLoading(true);
      const status = await apiService.getStatus();
      setData(status);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch data');
    } finally {
      setLoading(false);
    }
  };

  return { data, loading, error, refetch };
}
