import { mount } from 'svelte';
import './app.css';
import App from './App.svelte';
import PopupView from './lib/components/PopupView.svelte';

const isPopup = new URLSearchParams(window.location.search).get('view') === 'popup';
if (isPopup) {
  document.documentElement.classList.add('popup-mode');
}

const app = mount(isPopup ? PopupView : App, {
  target: document.getElementById('app')!,
});

export default app;
