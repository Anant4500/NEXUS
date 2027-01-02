import { useState } from 'react';
import { FormNotice } from '@/components/layout/AuthShell';
import { Button } from '@/components/ui/Button';
import { PasswordInput } from '@/components/ui/PasswordInput';
import { useFormFields } from '@/hooks/useFormFields';
import * as authService from '@/services/authService';

const EMPTY = { current: '', next: '', confirm: '' };

export function ChangePasswordForm({ onChanged, currentLabel = 'Current password' }) {
  const { form, setForm, field } = useFormFields(EMPTY);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.current || !form.next) {
      setError('Fill in every field.');
      return;
    }
    if (form.next !== form.confirm) {
      setError('The two new passwords are different.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      await authService.changePassword(form);
      setForm(EMPTY);
      await onChanged?.();
    } catch (err) {
      setError(err.message || 'The password could not be changed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4" noValidate>
      <FormNotice>{error}</FormNotice>
      <PasswordInput label={currentLabel} autoComplete="current-password" {...field('current')} />
      <PasswordInput label="New password" autoComplete="new-password" hint="At least 10 characters." {...field('next')} />
      <PasswordInput label="Repeat new password" autoComplete="new-password" {...field('confirm')} />
      <Button type="submit" loading={loading}>
        Change password
      </Button>
    </form>
  );
}
