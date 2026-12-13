#!/bin/bash
SERVER=10.207.154.243
IFACE=$(route -n get $SERVER 2>/dev/null | awk '/interface:/{print $2}')
MYIP=$(ipconfig getifaddr "$IFACE" 2>/dev/null)
if [ -z "$MYIP" ]; then
  echo "Could not find the Mac's IP. Is it connected to the network?"
  exit 1
fi
printf "%s slots=8\n%s slots=4\n" "$MYIP" "$SERVER" > $HOME/hosts
echo "Updated ~/hosts:"
cat $HOME/hosts
