import { useState } from 'react';
import { CheckCheck } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/modals/ConfirmDialog';
import { EditOnly } from '@/components/cases/EditOnly';
import { useToast } from '@/context/ToastContext';
import { analysisService } from '@/services/v1';

const GROUP = 50; // sent together, so the page can show how far it is

/**
 * Accept every listed item in one deliberate step. A call list can hold
 * hundreds of phones, which nobody can sensibly accept one by one.
 *
 * `category` is "entity" or "relationship"; `ids` are exactly the items shown.
 */
export function AcceptAll({ caseId, category, ids, onDone }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [done, setDone] = useState(null); // how many so far, while running
  if (ids.length < 2) return null;

  const what = category === 'entity' ? 'items' : 'links';
  const run = async () => {
    const all = [...ids];
    let accepted = 0;
    setDone(0);
    try {
      for (let i = 0; i < all.length; i += GROUP) {
        const r = await analysisService.bulkReview(caseId, category, 'confirm', all.slice(i, i + GROUP));
        accepted += r.applied;
        setDone(i + GROUP);
      }
      if (accepted === all.length) toast.success(`${accepted} ${what} accepted`);
      else toast.info(`${accepted} of ${all.length} ${what} accepted. The others were decided by someone else or still need a decision.`);
    } catch (err) {
      toast.error(`${accepted} ${what} were accepted, then it stopped: ${err.message}`);
    } finally {
      setDone(null);
      setAsking(false);
      onDone();
    }
  };

  return (
    <EditOnly>
      <Button size="sm" variant="outline" icon={CheckCheck} onClick={() => setAsking(true)}>
        Accept all {ids.length}
      </Button>
      <ConfirmDialog
        open={asking}
        onClose={() => done === null && setAsking(false)}
        onConfirm={run}
        tone="primary"
        title={`Accept all ${ids.length} ${what}?`}
        message={
          done === null
            ? `They become part of the case for the whole team, in your name. Reject the ones that do not belong first.`
            : `Accepting… ${Math.min(done, ids.length)} of ${ids.length}`
        }
        confirmLabel={`Accept all ${ids.length}`}
        loading={done !== null}
      />
    </EditOnly>
  );
}
