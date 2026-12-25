/** User accounts. Supervisors may list them; only administrators may change them. */
import { request } from './client';

export const listUsers = () => request('get', '/users');

/** @returns {{ user, temporary_password }} the password is shown only this once */
export const createUser = (payload) => request('post', '/users', payload);

/** Approve, change the role, or switch on/off. */
export const updateUser = (id, changes) => request('patch', `/users/${id}`, changes);

/** @returns {{ user, temporary_password }} */
export const resetPassword = (id) => request('post', `/users/${id}/reset-password`);

/** Turn down a request that was never approved. */
export const rejectRequest = (id) => request('delete', `/users/${id}`);
