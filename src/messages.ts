/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import type { ChainResult } from './engines/chain';
import type { EngineId } from './engines/types';

export interface TranslateMsg { type: 'translate'; id: number; text: string; from: string; to: string; engine?: EngineId }
export interface CancelMsg { type: 'cancel' }
export interface TtsMsg { type: 'tts'; text: string; lang: string }
export interface OpenOptionsMsg { type: 'openOptions' }
/** Chrome build: the user agreed to the data notice. Counts only from our own page. Answered once it is stored. */
export interface ConsentMsg { type: 'consent' }
/** Chrome build: the button in the bubble was pressed. Answers whether the user has agreed by now; if not, our page with the notice opens. */
export interface AskConsentMsg { type: 'askConsent' }
export type ToBackground = TranslateMsg | CancelMsg | TtsMsg | OpenOptionsMsg | ConsentMsg | AskConsentMsg;

/** Chrome build: refused, nothing was sent. The user has to agree to the data notice first. */
export interface NeedsConsent { needsConsent?: true }
export type TranslateReply = ChainResult & NeedsConsent & { id: number };
/** Firefox clones ArrayBuffers; Chrome serialises messages as JSON, so audio travels as base64 there. */
export type TtsReply = { ok: true; chunks: (ArrayBuffer | string)[] } | ({ ok: false } & NeedsConsent);

export interface CommandMsg { type: 'command'; name: 'translate-selection' }
/** Chrome build, from our page to the frame whose bubble asked: the user has agreed. */
export interface AgreedMsg { type: 'agreed' }
export type ToContent = CommandMsg | AgreedMsg;
