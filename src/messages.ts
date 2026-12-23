/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

import type { ChainResult } from './engines/chain';
import type { EngineId } from './engines/types';

export interface TranslateMsg { type: 'translate'; id: number; text: string; from: string; to: string; engine?: EngineId }
/** The bubble is closed: its translation and its voice, or only the voice. */
export interface CancelMsg { type: 'cancel'; only?: 'tts' }
export interface TtsMsg { type: 'tts'; text: string; lang: string }
export interface OpenOptionsMsg { type: 'openOptions' }
/** Chrome build: the user agreed to the data notice. Counts only from our own page. Answered once it is stored. */
export interface ConsentMsg { type: 'consent' }
/** Chrome build: the button in the bubble was pressed. Answers whether the user has agreed by now; if not, our page with the notice opens. */
export interface AskConsentMsg { type: 'askConsent' }
/** From a frame that is not the top one: the user pressed or typed in it. Goes on to the top frame as LastMsg. */
export interface HereMsg { type: 'here' }
export type ToBackground = HereMsg | TranslateMsg | CancelMsg | TtsMsg | OpenOptionsMsg | ConsentMsg | AskConsentMsg;

/** Chrome build: refused, nothing was sent. The user has to agree to the data notice first. */
export interface NeedsConsent { needsConsent?: true }
export type TranslateReply = ChainResult & NeedsConsent & { id: number };
/** Firefox clones ArrayBuffers; Chrome serialises messages as JSON, so audio travels as base64 there. */
export type TtsReply = { ok: true; chunks: (ArrayBuffer | string)[] } | ({ ok: false } & NeedsConsent);

/** To the top frame first; it answers with the id of the frame that is to get it instead. */
export interface CommandMsg { type: 'command'; name: 'translate-selection' }
/** Chrome build, from our page to the frame whose bubble asked: the user has agreed. */
export interface AgreedMsg { type: 'agreed' }
export interface LastMsg { type: 'last'; frame: number }
export type ToContent = CommandMsg | LastMsg | AgreedMsg;
