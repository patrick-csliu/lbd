function yes = lbd_meta_as_read(v, entry)
%LBD_META_AS_READ  Whether V is the metadata entry as it was read from the file (ENTRY, from
%lbd_read_meta): the same class and the same contents.
yes = ~isempty(entry) && isstruct(entry) && isfield(entry, 'Value') && ~isempty(entry.Value) ...
    && strcmp(class(v), class(entry.Value)) && isequal(v, entry.Value);
end
