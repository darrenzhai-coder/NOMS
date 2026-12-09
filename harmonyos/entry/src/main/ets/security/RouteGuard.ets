/**
 * Mobile route guard (H1-04). Server-side authorization remains authoritative;
 * this guard only prevents presenting a page the current role cannot use.
 *
 * Pages call the guard at the very start of aboutToAppear():
 *   if (!RouteGuard.ensureAuthenticated()) { return; }
 */
import { router } from '@kit.ArkUI';
import { AuthStore } from '../state/AuthStore';

export class RouteGuard {
  /** Return false and redirect to the login page when the session is not active. */
  static ensureAuthenticated(): boolean {
    if (AuthStore.loggedIn()) {
      return true;
    }
    router.replaceUrl({ url: 'pages/LoginPage' });
    return false;
  }

  /** Admin-only pages: redirect to login when signed out, else back to the home page. */
  static ensureAdmin(): boolean {
    if (!AuthStore.loggedIn()) {
      router.replaceUrl({ url: 'pages/LoginPage' });
      return false;
    }
    if (AuthStore.isAdmin()) {
      return true;
    }
    router.replaceUrl({ url: 'pages/MainPage' });
    return false;
  }
}