import { useCaseFile } from '@/pages/cases/CaseLayout';

/** Whether the signed-in user may change the open case. */
export function useCanEdit() {
  const open = useCaseFile();
  return open?.caseFile?.my_access?.can_edit ?? true;
}

/**
 * Hides buttons that change the case from people who may only read it. The
 * backend refuses them anyway; this keeps the screen free of dead ends.
 */
export function EditOnly({ children }) {
  return useCanEdit() ? children : null;
}
