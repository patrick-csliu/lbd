function v = version()
%LBD.VERSION  Package version and the newest LBD format version it reads and writes (a file is
%written with the lowest version its content needs).
v = struct('package', "3.1.0-dev", 'lbd_version', "3.0");
end
