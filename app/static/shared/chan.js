// The page's one socket to the server (V3-DESIGN.md §6, channel.js): what the server tells this
// page, and the commands this page sends. The page opens it once it has built its controls. It
// imports nothing of a page's, so a module may add its handlers as it loads.
import {Channel} from './channel.js';

export const chan=new Channel({url:(location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/ws',
                               topics:['status','settings','attendant','mic','voice','log','transcript']});
