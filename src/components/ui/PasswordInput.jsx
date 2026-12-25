import { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { Input } from './Input';

/** A password field with a show/hide button. */
export function PasswordInput(props) {
  const [visible, setVisible] = useState(false);
  const Icon = visible ? EyeOff : Eye;
  return (
    <div className="relative">
      <Input {...props} type={visible ? 'text' : 'password'} className="pr-9" />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? 'Hide password' : 'Show password'}
        className="absolute right-2 top-[26px] rounded p-1 text-navy-300 transition-colors hover:text-navy-700"
      >
        <Icon className="h-3.5 w-3.5" aria-hidden />
      </button>
    </div>
  );
}
