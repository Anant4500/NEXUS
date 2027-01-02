import { useState } from 'react';

/**
 * The state of a form of text fields.
 *
 * `field(key)` gives an input its value and keeps what is typed:
 * `<Input label="Name" {...field('name')} />`
 */
export function useFormFields(initial) {
  const [form, setForm] = useState(initial);
  const field = (key) => ({
    value: form[key],
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });
  return { form, setForm, field };
}
