import { AuthShell } from '@/components/layout/AuthShell';
import { ChangePasswordForm } from '@/components/account/ChangePasswordForm';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

/** Shown instead of the workspace after signing in with a temporary password. */
export function ChangePasswordPage() {
  useDocumentTitle('Choose a password');
  const { refresh, logout } = useAuth();
  const toast = useToast();

  return (
    <AuthShell
      title="Choose your password"
      description="You signed in with a temporary password. Choose one that only you know to continue."
    >
      <div className="mt-7">
        <ChangePasswordForm
          currentLabel="Temporary password"
          onChanged={async () => {
            await refresh();
            toast.success('Password changed');
          }}
        />
      </div>
      <button
        type="button"
        onClick={logout}
        className="mt-4 text-[12.5px] font-medium text-navy-400 underline underline-offset-2 hover:text-navy-800"
      >
        Sign out
      </button>
    </AuthShell>
  );
}
