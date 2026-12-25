import { Component } from 'react';
import { ErrorState } from '@/components/ui/ErrorState';

/**
 * Contains a page that crashes, so the menu and header stay usable instead of
 * the whole screen going blank. Recovers by itself when `page` changes.
 */
export class PageErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate(previous) {
    if (this.state.failed && previous.page !== this.props.page) {
      this.setState({ failed: false });
    }
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <ErrorState
        title="This page could not be shown"
        description="Something went wrong while drawing it. Your data is safe. Try again, or open another page."
        onRetry={() => this.setState({ failed: false })}
      />
    );
  }
}
