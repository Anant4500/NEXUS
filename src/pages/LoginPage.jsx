import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AuthShell, FormNotice } from '@/components/layout/AuthShell';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { PasswordInput } from '@/components/ui/PasswordInput';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import * as authService from '@/services/authService';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

export function LoginPage() {
  useDocumentTitle('Sign in');
  const { login } = useAuth();
  const toast = useToast();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [canRequest, setCanRequest] = useState(false);

  // Also tells the visitor straight away when the server is not running.
  useEffect(() => {
    let active = true;
    authService
      .getOptions()
      .then((o) => active && setCanRequest(o.signup_enabled))
      .catch((e) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError('Enter your email and password.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      // The route guard moves on to the workspace once the user is set.
      const user = await login(email, password);
      toast.success(`Welcome, ${user.name.split(' ')[0]}`);
    } catch (err) {
      setError(err.message || 'Sign-in failed.');
      setLoading(false);
    }
  };

  return (
    <AuthShell title="Sign in" description="Use your department account to open the workspace.">
      <form onSubmit={handleSubmit} className="mt-7 space-y-4" noValidate>
        <FormNotice>{error}</FormNotice>
        <Input
          label="Email"
          type="email"
          autoComplete="username"
          autoFocus
          placeholder="name@agency.gov.in"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <PasswordInput
          label="Password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" loading={loading} className="w-full" size="lg">
          Sign in
        </Button>
      </form>

      <p className="mt-4 text-center text-[12.5px] text-navy-400">
        {canRequest ? (
          <>
            No account yet?{' '}
            <Link to="/signup" className="font-medium text-navy-800 underline underline-offset-2">
              Request access
            </Link>
          </>
        ) : (
          'Ask an administrator for an account or a new password.'
        )}
      </p>
    </AuthShell>
  );
}
