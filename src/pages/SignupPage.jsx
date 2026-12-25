import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AuthShell, FormNotice } from '@/components/layout/AuthShell';
import { Button, buttonClasses } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { PasswordInput } from '@/components/ui/PasswordInput';
import * as authService from '@/services/authService';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

const EMPTY = { name: '', email: '', password: '', confirm: '' };

/** Ask for an account. It opens only after an administrator approves it. */
export function SignupPage() {
  useDocumentTitle('Request access');
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);

  const field = (key) => ({
    value: form[key],
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.name.trim() || !form.email.trim() || !form.password) {
      setError('Fill in every field.');
      return;
    }
    if (form.password !== form.confirm) {
      setError('The two passwords are different.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      await authService.requestAccount(form);
      setSent(true);
    } catch (err) {
      setError(err.message || 'The request could not be sent.');
    } finally {
      setLoading(false);
    }
  };

  if (sent) {
    return (
      <AuthShell title="Request sent">
        <div className="mt-7 space-y-4">
          <FormNotice tone="success">
            An administrator will review your request. You can sign in with this email and password once it is approved.
            If you already have an account, sign in as usual.
          </FormNotice>
          <Link to="/login" className={buttonClasses('primary', 'lg', 'w-full')}>
            Back to sign in
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Request access" description="An administrator approves every new account.">
      <form onSubmit={handleSubmit} className="mt-7 space-y-4" noValidate>
        <FormNotice>{error}</FormNotice>
        <Input label="Full name" autoComplete="name" autoFocus {...field('name')} />
        <Input label="Work email" type="email" autoComplete="username" placeholder="name@agency.gov.in" {...field('email')} />
        <PasswordInput label="Password" autoComplete="new-password" hint="At least 10 characters." {...field('password')} />
        <PasswordInput label="Repeat password" autoComplete="new-password" {...field('confirm')} />
        <Button type="submit" loading={loading} className="w-full" size="lg">
          Send request
        </Button>
      </form>
      <p className="mt-4 text-center text-[12.5px] text-navy-400">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-navy-800 underline underline-offset-2">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}
