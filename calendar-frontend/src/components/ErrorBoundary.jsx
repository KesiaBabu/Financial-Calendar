import React from 'react';

export default class ErrorBoundary extends React.Component {
  constructor(p) { super(p); this.state = { err: null }; }
  static getDerivedStateFromError(err) { return { err }; }
  componentDidCatch(err) { console.error('Panel crashed:', err); }
  render() {
    if (!this.state.err) return this.props.children;
    return <div className="empty" role="alert">This panel failed to render. <button className="btn" onClick={() => this.setState({ err: null })}>Retry</button></div>;
  }
}
