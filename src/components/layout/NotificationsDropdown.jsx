/** Opens under the bell. The backend does not send alerts yet, so it says so. */
export function NotificationsDropdown() {
  return (
    <div className="w-[300px] px-3.5 py-4">
      <p className="text-[12.5px] font-medium text-navy-700">No notifications</p>
      <p className="mt-1 text-[11.5px] leading-relaxed text-navy-400">
        Alerts are not available yet. The Team tab of a case shows what its team has done.
      </p>
    </div>
  );
}
