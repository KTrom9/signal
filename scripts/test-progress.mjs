import test from 'node:test';
import assert from 'node:assert/strict';
import {latestItem,feedUrl} from '../api/podcast-feeds.js';
test('Uploads playlist resolves to an Atom channel feed',()=>{
 assert.equal(feedUrl('https://www.youtube.com/playlist?list=UUH4on-ShrrZdKnjZDvbvFUw'),'https://www.youtube.com/feeds/videos.xml?channel_id=UCH4on-ShrrZdKnjZDvbvFUw');
 assert.equal(latestItem('<entry><title>A &amp; B</title><published>2026-12-30T10:00:00Z</published></entry>').title,'A & B');
 assert.equal(feedUrl('https://feeds.example/rss'),'https://feeds.example/rss');
});
