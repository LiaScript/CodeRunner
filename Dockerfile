FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN sed -i 's/main$/main contrib non-free non-free-firmware/' /etc/apt/sources.list && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
    firejail \
    apt-utils \
    curl \
    git \
    make \
    cmake \
    software-properties-common \
    tar \
    xz-utils \
    python3-dev \
    pkg-config \
    build-essential \
    # C/C++
    gcc-12 \
    gcc-12-base \
    g++-12 \
    libstdc++-12-dev \
    # Python
    python2.7 \
    # Python3
    python3 \
    python3-pip \
    ninja-build \
    ffmpeg \
    libcairo2-dev \
    libpango1.0-dev \
    # MONO
    mono-complete \
    mono-mcs \
    # GO
    golang-go \
    # RUST
    rustc \
    # Haskell
    ghc \
    # .NET 8
    dotnet8 apt-transport-https \
    # Perl
    perl \
    # Ruby
    ruby-full \
    # Assembly
    nasm \
    # ADA
    gnat-12 \
    # Elixir
    erlang-dev elixir \
    # Latex
    # texlive-latex-base alone is not enough for Manim's Tex/MathTex:
    #   - texlive-latex-extra provides standalone.cls + preview.sty
    #     (Manim's default \documentclass[preview]{standalone})
    #   - dvisvgm converts the compiled DVI/PDF to SVG (Manim calls it last)
    #   - fonts-recommended / science avoid follow-up font & amsmath errors
    texlive-latex-base \
    texlive-latex-extra \
    texlive-fonts-recommended \
    texlive-science \
    dvisvgm \
    # COBOL
    gnucobol \
    # Fortran
    gfortran \
    # Algol
    algol68g \
    # Prolog
    swi-prolog \
    # Forth
    gforth \
    # Pascal
    # without fpc-source, fp-docs, fp-ide, fp-utils (~300 MB), all units stay
    fp-compiler fp-units-rtl fp-units-base fp-units-db fp-units-fcl fp-units-fv \
    fp-units-gfx fp-units-gtk2 fp-units-math fp-units-misc fp-units-multimedia fp-units-net \
    # OCaml
    ocaml \
    # Scheme
    guile-3.0 \
    # Smalltalk
    gnu-smalltalk \
    # Groovy
    groovy \
    # Scala
    scala \
    # Racket
    racket \
    # Tcl
    tcl \
    # PostScript
    ghostscript \
    # Lua
    lua5.4 \
    # D
    gdc \
    # Verilog
    iverilog \
    # VHDL
    ghdl \
    # Octave
    octave \
    # COQ
    coq \
    # VALA
    valac \
    # Standard ML
    smlnj \
    # PHP
    php \
    # NodeJS
    nodejs \
    npm \
    # AWK
    gawk \
    # REXX
    regina-rexx \
    # Haxe
    haxe \
    # Modula-2
    gm2 \
    libgm2-12-dev \
    # Objective-C
    gobjc \
    # Objective-C++
    gobjc++ \
    # Basic
    bwbasic \
    # Inform
    inform \
    frotz \
    ncurses-bin \
    musl \
    # R
    r-base \
    r-cran-car \
    r-cran-mapdata \
    r-cran-reshape && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

##################################################################################
### JAVA
#RUN apt-get install -y default-jdk
RUN curl -O https://download.oracle.com/java/25/latest/jdk-25_linux-x64_bin.deb \
    && dpkg -i jdk-25_linux-x64_bin.deb \
    && rm jdk-25_linux-x64_bin.deb

### Julia
# The juliaup launcher looks in $HOME, which is not /root on Heroku (non-root user),
# so the toolchain is moved to /opt and the real binary is linked.
RUN curl -fsSL https://install.julialang.org | sh -s -- -y \
    && mv /root/.julia/juliaup/julia-*/ /opt/julia \
    && rm -rf /root/.juliaup /root/.julia/juliaup \
    && chmod -R a+rX /opt/julia \
    && ln -s /opt/julia/bin/julia /usr/local/bin/julia

### Zig
RUN curl -fLO https://ziglang.org/download/0.14.0/zig-linux-x86_64-0.14.0.tar.xz \
    && tar -xf zig-linux-x86_64-0.14.0.tar.xz \
    && rm zig-linux-x86_64-0.14.0.tar.xz \
    && mv zig-linux-x86_64-0.14.0/ /opt/ \
    && ln -s /opt/zig-linux-x86_64-0.14.0/zig /usr/local/bin/zig

### Nim (same as Julia: real binary in /opt, the choosenim shim needs $HOME)
RUN curl -O https://nim-lang.org/choosenim/init.sh -sSf \
    && sh init.sh -y \
    && rm init.sh \
    && mv /root/.choosenim/toolchains/nim-*/ /opt/nim \
    && rm -rf /root/.choosenim /root/.nimble /opt/nim/doc /opt/nim/tests \
    && chmod -R a+rX /opt/nim \
    && ln -s /opt/nim/bin/nim /usr/local/bin/nim

## V-lang
RUN git clone https://github.com/vlang/v && \
    cd v &&\
    make && \
    ./v symlink && \
    rm -rf .git vc

### Python3
# Install the latest version of meson
RUN pip3 install --no-cache-dir --upgrade meson \
    && pip3 install --no-cache-dir \
    matplotlib \
    numpy \
    opencv-contrib-python \
    pyarrow \
    pandas \
    scipy \
    sympy \
    pyyaml \
    pycairo \
    manim \
    mistralai

### Clojure
RUN curl -L -O https://github.com/clojure/brew-install/releases/latest/download/linux-install.sh \
    && chmod +x linux-install.sh \
    && ./linux-install.sh \
    && rm linux-install.sh \
    && clojure -e "(println \"First run clojure to install libs...\")"

### APL
RUN curl -O https://www.dyalog.com/uploads/php/download.dyalog.com/download.php?file=19.0/linux_64_19.0.50027_unicode.x86_64.deb \
    && dpkg -i linux_64_19.0.50027_unicode.x86_64.deb \
    && rm linux_64_19.0.50027_unicode.x86_64.deb \
    && cd /opt/mdyalog/19.0/64/unicode \
    && rm -rf libcef.so libGLESv2.so libEGL.so libvk_swiftshader.so help locales RIDEapp

### IO
# Install dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libffi-dev \
    libpcre3-dev \
    libxml2-dev \
    libssl-dev \
    zlib1g-dev && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Clone the Io language repository with submodules (native branch for CMake build)
RUN git clone --recurse-submodules --branch native https://github.com/IoLanguage/io.git && \
    cd io && \
    mkdir build && \
    cd build && \
    cmake .. -DCMAKE_BUILD_TYPE=Release && \
    make -j"$(nproc)" && \
    make install && \
    cd ../.. && \
    rm -rf io

# Solidity
RUN npm install --global solc && \
    npm cache clean --force

# Q# (Quantum)
#RUN dotnet tool install -g Microsoft.Quantum.IQSharp

# SelectScript
RUN curl https://raw.githubusercontent.com/technomancy/leiningen/stable/bin/lein \
    -o /usr/local/bin/lein \
    && chmod +x /usr/local/bin/lein \
    && git clone --recursive  https://github.com/andre-dietrich/SelectScriptC.git \
    && cd SelectScriptC \
    && make \
    && make install \
    && cd / \
    && rm -rf SelectScriptC

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libobjc-12-dev \
    gnustep \
    gnustep-devel \
    libgnustep-base-dev \
    libblocksruntime-dev \
    clang && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

### Kotlin (modern release, compatible with JDK 25)
RUN KOTLIN_VERSION=$(curl -s https://api.github.com/repos/JetBrains/kotlin/releases/latest \
        | python3 -c "import sys,json; print(json.load(sys.stdin)['tag_name'].lstrip('v'))") \
    && curl -L "https://github.com/JetBrains/kotlin/releases/download/v${KOTLIN_VERSION}/kotlin-compiler-${KOTLIN_VERSION}.zip" \
        -o /tmp/kotlin.zip \
    && python3 -c "import zipfile; zipfile.ZipFile('/tmp/kotlin.zip').extractall('/opt/')" \
    && rm /tmp/kotlin.zip \
    && chmod +x /opt/kotlinc/bin/* \
    && ln -sf /opt/kotlinc/bin/kotlinc /usr/local/bin/kotlinc \
    && ln -sf /opt/kotlinc/bin/kotlin /usr/local/bin/kotlin

### Gleam (JavaScript target, executed with Bun)
# Ubuntu 22.04 ships Erlang/OTP 24 and Node.js 12, both too old for current Gleam.
# Bun is a single binary with its own name, so it does not touch the system node
# or erlang that other languages (Elixir, NodeJS, Solidity) depend on.
# Binaries go to /usr/local/bin, because firejail --private hides /root.
# The baseline Bun build is used, because the standard x64 build needs AVX2,
# which older servers, VMs with a default CPU type and Rosetta do not offer.
ARG GLEAM_VERSION=v1.19.0
ARG BUN_VERSION=v1.4.5
RUN curl -fsSL "https://github.com/gleam-lang/gleam/releases/download/${GLEAM_VERSION}/gleam-${GLEAM_VERSION}-x86_64-unknown-linux-musl.tar.gz" \
        | tar -xz -C /usr/local/bin gleam \
    && curl -fsSL -o /tmp/bun.zip "https://github.com/oven-sh/bun/releases/download/bun-${BUN_VERSION}/bun-linux-x64-baseline.zip" \
    && python3 -c "import zipfile; zipfile.ZipFile('/tmp/bun.zip').extractall('/tmp/bun')" \
    && install -m 755 /tmp/bun/bun-linux-x64-baseline/bun /usr/local/bin/bun \
    && rm -rf /tmp/bun /tmp/bun.zip

# Template project with gleam_stdlib downloaded and precompiled, so a build
# neither contacts Hex nor compiles the standard library for every new project.
# compiler/gleam.py copies this into every working directory before `gleam build`.
ENV GLEAM_TEMPLATE=/opt/gleam-template
RUN mkdir -p /opt/gleam-template/src && cd /opt/gleam-template \
    && printf 'name = "main"\nversion = "1.0.0"\ntarget = "javascript"\n\n[javascript]\nruntime = "bun"\n\n[dependencies]\ngleam_stdlib = ">= 0.44.0 and < 2.0.0"\n' > gleam.toml \
    && printf 'import gleam/io\n\npub fn main() {\n  io.println("warm-up")\n}\n' > src/main.gleam \
    && gleam build \
    && gleam run --no-print-progress \
    && rm -rf src build/dev/javascript/main \
    && chmod -R a+rX /opt/gleam-template

#############################################################################################
COPY . /coderunner
WORKDIR "/coderunner"

RUN pip3 install --no-cache-dir -r requirements.txt

RUN chmod u+s /usr/bin/firejail

# For some reasons firejail needs to be run multiple times to work
RUN firejail || true
RUN firejail || true
RUN firejail || true
RUN firejail || true
RUN firejail || true

RUN firejail || true
RUN firejail || true
RUN firejail || true
RUN firejail || true
RUN firejail || true

# Modula 2 requirement
ENV GM2PATH=/usr/share/gm2

RUN mv /usr/bin/gm2 /usr/bin/gm2.real && \
    printf '#!/bin/sh\nexec /usr/bin/gm2.real -g -I. -flibs=pim,iso,cor "$@"\n' > /usr/bin/gm2 && \
    chmod +x /usr/bin/gm2 

# Create Objective-C compiler script with GNUstep configuration
RUN printf '#!/bin/bash\n\
    if [ $# -lt 1 ]; then\n\
    echo "Usage: gobjc source_file [output_name]"\n\
    exit 1\n\
    fi\n\
    \n\
    SOURCEFILE="$1"\n\
    FILENAME=$(basename -- "$SOURCEFILE")\n\
    BASENAME="${FILENAME%%.*}"\n\
    \n\
    # Use second argument as output name if provided, otherwise use source basename\n\
    OUTPUT="${2:-$BASENAME}"\n\
    \n\
    . /usr/share/GNUstep/Makefiles/GNUstep.sh\n\
    gcc -std=gnu11 -x objective-c $(gnustep-config --objc-flags) -o "$OUTPUT" "$SOURCEFILE" $(gnustep-config --base-libs)\n\
    ' > /usr/local/bin/gobjc && \
    chmod +x /usr/local/bin/gobjc

EXPOSE 4000

##ENTRYPOINT ["python3","-m","server","--host","0.0.0.0","--port","4000"]
CMD python3 -m server --host 0.0.0.0 --port $PORT
