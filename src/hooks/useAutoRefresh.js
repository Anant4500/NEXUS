import { useEffect } from 'react';

/**
 * Keep a screen current while teammates work on the same case.
 *
 * Calls `reload` on an interval while the browser tab is visible, and once
 * when the user comes back to it. `reload` should be the one returned by
 * `useCnaResource`, which keeps the current data on screen meanwhile.
 */
export function useAutoRefresh(reload, seconds = 10) {
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === 'visible') reload();
    };
    const timer = setInterval(refresh, seconds * 1000);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [reload, seconds]);
}
