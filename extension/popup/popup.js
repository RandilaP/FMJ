
// These variables point to elements in popup.html so JavaScript can update them.
const extractLinksButton = document.getElementById('extractLinksButton');
const linksContainer = document.getElementById('linksContainer');

function showMessage(message) {
    // Remove any old links or messages before showing the new message.
    linksContainer.replaceChildren();
    const messageElement = document.createElement('p');
    messageElement.textContent = message;
    linksContainer.appendChild(messageElement);
}

function showSaveStatus(message) {
    // Keep the displayed links visible while adding the save result underneath.
    const statusElement = document.createElement('p');
    statusElement.textContent = message;
    linksContainer.appendChild(statusElement);
}

function displayLinks(links) {
    linksContainer.replaceChildren();

    // This happens when the page has no matching Greenhouse links.
    if (links.length === 0) {
        showMessage('No matching Greenhouse links found on this page.');
        return;
    }

    // A DocumentFragment lets us build all the elements in memory first,
    // then add them to the popup in one operation.
    const fragment = document.createDocumentFragment();
    links.forEach(({ href }) => {
        const linkElement = document.createElement('a');
        linkElement.href = href;
        linkElement.textContent = href;
        // Open the extracted link in a new browser tab.
        linkElement.target = '_blank';
        // Prevent the new tab from accessing the popup's window object.
        linkElement.rel = 'noopener noreferrer';
        fragment.appendChild(linkElement);
        // Add a line break so each link appears on its own line.
        fragment.appendChild(document.createElement('br'));
    });
    linksContainer.appendChild(fragment);
}

//send the data to the server
async function sendLinksToServer(links) {
    const response = await fetch('http://localhost:8000/jobs/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(links.map(({ href }) => href))
    });

    if (!response.ok) {
        throw new Error(`Server returned ${response.status}: ${await response.text()}`);
    }

    return await response.json();
}

// Ask the webpage for links. If the content script was not loaded yet,
// inject it into the current tab and try the request one more time.
async function requestLinksFromTab(tabId) {
    try {
        return await chrome.tabs.sendMessage(tabId, {
            type: 'extractLinks'
        });
    } catch (error) {
        if (!error.message?.includes('Receiving end does not exist')) {
            throw error;
        }

        await chrome.scripting.executeScript({
            target: { tabId },
            files: ['scripts/content.js']
        });

        return await chrome.tabs.sendMessage(tabId, {
            type: 'extractLinks'
        });
    }
}

// Wait until the user clicks the button before starting extraction.
extractLinksButton.addEventListener('click', async () => {
    // Prevent duplicate clicks while the request is in progress.
    extractLinksButton.disabled = true;
    showMessage('Extracting links...');

    try {
        // Find the currently selected tab in the focused browser window.
        const [tab] = await chrome.tabs.query({
            active: true,
            lastFocusedWindow: true
        });

        if (!tab?.id) {
            throw new Error('No active tab found.');
        }

        // Ask content.js, which is running inside the selected webpage,
        // to find and return the matching links.
        const response = await requestLinksFromTab(tab.id);
        displayLinks(response.links);
        await sendLinksToServer(response.links);
        showSaveStatus(`Saved ${response.links.length} link(s) to the database.`);
    } catch (error) {
        // Chrome blocks restricted pages, and the server must also be running.
        showMessage('Unable to extract links or save them. Check the page and server.');
        console.error(error);
    } finally {
        // Re-enable the button whether extraction succeeded or failed.
        extractLinksButton.disabled = false;
    }
});
