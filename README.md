# Attorney Adventure Translator

[简体中文](readme-CN.md)

Translate the Steam edition of **Attorney Adventure** on Windows, including menus, case files, courtroom dialogue and local AI matches. To play in Simplified Chinese, install the shared translation pack below. No translation account or API key is required.

## Play in Simplified Chinese

[Download the Windows app (v0.1.8.1)](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/download/v0.1.8.1/AttorneyAdventureTranslator-v0.1.8.1.exe) · [Download the Chinese pack (zh-CN.json)](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/download/v0.1.8.1/zh-CN.json)

1. Download both files. Run the EXE from a folder you can write to. Click **EN** in the lower left to switch the app to English.
2. In **Workspace**, select the game folder, set **Target language** to **Simplified Chinese** and click **Scan game**. To find the folder, right-click the game in Steam and choose **Manage → Browse local files**. The folder may be named `Alien Attorney Adventure`.
3. Open **Translation Memory → Import memory…**, select `zh-CN.json` and confirm.
4. Close the game. In **Workspace**, click **Install patch…**, then start the game from Steam.

The pack contains 14,718 machine-translated entries. It fills only matching empty entries and leaves your edits intact. The number imported depends on your game version and existing translations. A second import may add zero entries.

**Personal backups work differently.** Importing a file you created with **Export memory…** can replace matching unlocked translations. Both import methods preserve locked entries.

## Known limitations

- **English can remain after translation finishes.** Progress covers scanned text only. The game builds some lines during play. Missed text collection can catch some of these. Names, places and case numbers may stay in English intentionally.
- **Check numbers in context.** One career statistic about months shaved off clients’ sentences was translated as months without clients. If a prison term, deadline or time cost seems wrong, compare it with the original in Translation Memory.
- **Automated review can miss mistakes or suggest cosmetic changes.** Check suggestions before accepting them. Rescanning keeps matching translations, including mistakes.

## In-game input and search (beta)

- For charging decisions and plea negotiations, search the charge catalog in English or Chinese. Check ambiguous matches and spelling suggestions before submitting. The game supplies police recommendations. You decide whether the evidence supports a charge.
- Search evidence, contacts, legal terms and authorities using the displayed translation or English text. If a field or game version doesn't support translated search, use the English name.
- Courtroom rhetoric recognizes some Simplified and Traditional Chinese keywords. Each IRAC field still requires at least 40 characters. The patch preserves free text, names, case numbers, shortcuts and game data.

## Updates and restoration

- **App update.** Put the [new EXE](https://github.com/fuzhu0102/AttorneyAdventureTranslator/releases/latest) in the same folder. Keep `config.json` and `translation-memory`.
- **Game update.** Scan again. Reimport the pack or translate new entries, then close the game and reinstall the patch.
- **Return to English.** Close the game and choose **Workspace → Restore original…**.

## Advanced options

<details>
<summary>Translate missing text or choose another language</summary>

1. Select your target language in Workspace and scan the game. In **Settings**, choose a provider and sign in or enter its API key. For **ChatGPT subscription**, sign in through your browser, select a model and use **Manage usage** to check your allowance. **Test connection** translates one sentence.
2. Save the model profile and prompt profile separately. The model profile stores the provider, model and request settings. The prompt profile stores translation and review instructions plus the glossary. The app uses your current edits during the session. Click **Save** for each profile you want to keep after closing the app.
3. Click **Translate** in Workspace. The estimated finish time appears once enough entries are complete. To stop, click **Pause** and wait for confirmation before closing. Resume later to keep going.
4. Close the game and install the patch again to see your changes.

Online services receive the text and relevant context. They may charge you or use subscription credits. To keep an API key between sessions, select **Remember the key on this Windows PC**.

Translation and review have separate context settings, from 0 to 30 entries per side. Nearby lines, interface labels, charge names and explanations of numbers help the model interpret the text. Hover over a circled question mark for details.

</details>

<details>
<summary>Review, edit or retranslate entries</summary>

- Use **Start review** to have a language model check individual entries or whole segments. Open **Review suggestions…** to compare the source, current translation and proposed change. Choose which changes to apply.
- Double-click an entry in Translation Memory to edit it. Lock the result to protect it. To redo a few entries, select them and choose **Retranslate selected…**.
- **Retranslate all unlocked…** includes both existing translations and empty entries. The confirmation shows the entry count and warns about possible charges. Your provider sets the price.

</details>

<details>
<summary>Submit a Batch job</summary>

Choose OpenAI API or a Custom provider that supports Batch. Select **Quick translation** or **Context-aware translation**. **Batch translation…** submits untranslated, unlocked entries. **Batch retranslate all…** includes existing unlocked translations.

Processing can take 24 hours. Pricing depends on the provider. While a job is pending, the app pauses immediate translation and retranslation. Reopen the app, scan the game and select **Check Batch job** to retrieve results.

**Pausing or forgetting a job does not cancel it with the provider.** Forgetting removes the local link to its results. Resubmitting may cost you twice.

</details>

<details>
<summary>Import a glossary</summary>

In Settings, select **Import glossary** and choose a UTF-8 file. For CSV or TSV, put the source term in the first column and the translation in the second. For TXT, use one pair per line, such as `Checking account = 支票账户`. A conflict leaves the existing glossary unchanged. Check the imported terms and save the prompt profile.

Built-in prompts send only matching terms when the glossary follows this format. An unrecognized format may send the entire glossary. In a custom prompt, `{glossary}` inserts the full glossary.

</details>

<details>
<summary>Collect missed text while playing (beta)</summary>

Collection is off by default. After turning it on or off, save the setting and reinstall or export the patch. The game records unmatched text locally. Some records use placeholders for changing values. Others may contain names and story details, so check them before sending them to a provider.

Open **Missed text → Read and analyze** to search records, inspect samples and counts, or ignore and restore records. Check suspected templates before adding them, then confirm separately before translating. Existing translations and locked entries are preserved.

Raw missed text logs are written to `%APPDATA%\attorney-adventure\AttorneyAdventureTranslator`. Collection stops at 8 MiB without overwriting records. To resume, close the game, review the records and move the log to an archive folder. After you click **Read and analyze**, the analysis results and record copies are saved in `translation-memory/translations.db` in the portable folder so they can be kept across PCs. To clear collected data before migrating or sharing the portable folder, click **Clear records…** on the **Missed text** page at any time.

</details>

## Settings and saved translations

Open **Settings → Open data folder** to find these files beside the EXE.

| Item | Contents |
| --- | --- |
| `config.json` | Settings and saved profiles |
| `translation-memory` | Translations, review suggestions, analyzed missed text records and the original game backup |
| `logs` | Diagnostics, also available in **Workspace → Run log…**. They exclude API keys, source text and translations. |

When moving to another PC, copy `config.json` and `translation-memory` with the EXE. Sign in again or re-enter keys if needed. On first launch with an empty data folder, the app looks for older settings and translations in your Windows user directory. Raw missed text logs stay in `%APPDATA%\attorney-adventure\AttorneyAdventureTranslator`; clicking **Read and analyze** copies the analyzed results and records into `translation-memory/translations.db` so they travel with the portable folder. Before migrating or sharing that folder, you can clear the collected records with **Missed text → Clear records…** at any time. **Clear records…** removes the analyzed records for the current game version and target language from `translation-memory/translations.db` in the portable folder. Saved translations and raw logs under `%APPDATA%` are not affected; if the raw log has not been moved, **Read and analyze** imports it again.

Older custom prompts and glossaries appear in the prompt profile. Save it to keep imported edits. Unmodified built-in prompts update automatically.

## License

The translator is licensed under the [GNU General Public License v3](LICENSE). The game and its assets belong to their respective rights holders.
