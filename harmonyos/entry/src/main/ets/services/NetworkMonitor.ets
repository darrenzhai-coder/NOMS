/** Network availability monitoring (H1-07). */
import { connection } from '@kit.NetworkKit';
import { hilog } from '@kit.PerformanceAnalysisKit';

const DOMAIN: number = 0x1004;

export type NetworkListener = (online: boolean) => void;

export class NetworkMonitor {
  private static online: boolean = true;
  private static listener: NetworkListener | null = null;
  private static netConnection: connection.NetConnection | null = null;

  static async init(context: object): Promise<void> {
    if (NetworkMonitor.netConnection !== null) {
      return;
    }
    try {
      const netConnection: connection.NetConnection = connection.createNetConnection();
      netConnection.register((err) => {
        if (err) {
          hilog.warn(DOMAIN, 'NOM', 'network listener error: %{public}s', JSON.stringify(err));
        }
      });
      netConnection.on('netAvailable', () => {
        NetworkMonitor.mark(true);
      });
      netConnection.on('netLost', () => {
        NetworkMonitor.mark(false);
      });
      NetworkMonitor.netConnection = netConnection;
      NetworkMonitor.mark(true);
    } catch (err) {
      hilog.warn(DOMAIN, 'NOM', 'network monitor init failed: %{public}s', JSON.stringify(err));
    }
  }

  private static mark(online: boolean): void {
    if (NetworkMonitor.online === online) {
      return;
    }
    NetworkMonitor.online = online;
    AppStorage.setOrCreate('net.online', online);
    if (NetworkMonitor.listener !== null) {
      NetworkMonitor.listener(online);
    }
  }

  static setListener(listener: NetworkListener): void {
    NetworkMonitor.listener = listener;
  }

  static isOnline(): boolean {
    return NetworkMonitor.online;
  }

  static async stop(): Promise<void> {
    if (NetworkMonitor.netConnection !== null) {
      NetworkMonitor.netConnection.unregister((err) => {
        if (err) {
          hilog.warn(DOMAIN, 'NOM', 'network unregister error: %{public}s', JSON.stringify(err));
        }
      });
      NetworkMonitor.netConnection = null;
    }
  }
}