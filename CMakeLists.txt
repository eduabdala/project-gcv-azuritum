cmake_minimum_required(VERSION 3.21)

# Hoje o projeto e 100% Python: o CMake atua como orquestrador de tarefas
# (venv, testes, empacotamento). A linguagem C esta declarada para que a
# migracao futura do pipeline de visao para C++ nao exija reescrever este
# arquivo, apenas adicionar os targets nativos.
project(gestos VERSION 0.1.0 LANGUAGES NONE)

find_package(Python3 3.11 REQUIRED COMPONENTS Interpreter)

set(VENV_DIR ${CMAKE_SOURCE_DIR}/.venv)
if(WIN32)
    set(VENV_PY ${VENV_DIR}/Scripts/python.exe)
else()
    set(VENV_PY ${VENV_DIR}/bin/python)
endif()

if(WIN32)
    set(PLATFORM_EXTRA ".")
else()
    set(PLATFORM_EXTRA ".[linux]")
endif()

# --- venv -------------------------------------------------------------------
add_custom_command(
    OUTPUT ${VENV_PY}
    COMMAND ${Python3_EXECUTABLE} -m venv ${VENV_DIR}
    COMMENT "Criando ambiente virtual em .venv"
    VERBATIM
)

add_custom_target(venv DEPENDS ${VENV_PY})

# nome "install" e reservado pelo CMake, dai "deps"
add_custom_target(deps
    COMMAND ${VENV_PY} -m pip install --upgrade pip
    COMMAND ${VENV_PY} -m pip install -e "${PLATFORM_EXTRA}"
    DEPENDS ${VENV_PY}
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
    COMMENT "Instalando o pacote e dependencias"
    VERBATIM
)

# --- modelo -----------------------------------------------------------------
add_custom_target(model
    COMMAND ${VENV_PY} -m gestos fetch-model
    DEPENDS ${VENV_PY}
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
    COMMENT "Baixando o modelo hand_landmarker"
    VERBATIM
)

# --- qualidade --------------------------------------------------------------
add_custom_target(check
    COMMAND ${VENV_PY} -m compileall -q src/gestos
    COMMAND ${VENV_PY} -c "import gestos.cli, gestos.engine, gestos.actions, gestos.gestures, gestos.tracker, gestos.camera, gestos.filters, gestos.paths; print('imports ok')"
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
    COMMENT "Verificando sintaxe e imports"
    VERBATIM
)

enable_testing()

# Geradores multi-config (Visual Studio) exigem -C <config> no ctest. Os testes
# aqui nao dependem de configuracao, entao valem para todas.
set(CMAKE_CONFIGURATION_TYPES "Debug;Release" CACHE STRING "" FORCE)

add_test(NAME imports
         COMMAND ${VENV_PY} -c "import gestos.cli; print('ok')"
         WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
add_test(NAME cli_help
         COMMAND ${VENV_PY} -m gestos --help
         WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
add_test(NAME paths_resolvem
         COMMAND ${VENV_PY} -c "from gestos.paths import default_config; assert default_config().exists(); print('ok')"
         WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
add_test(NAME gestos_e_acoes
         COMMAND ${VENV_PY} tests/test_gestures.py
         WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})

# --- distribuicao -----------------------------------------------------------
add_custom_target(wheel
    COMMAND ${VENV_PY} -m pip install --quiet build
    COMMAND ${VENV_PY} -m build --wheel --outdir ${CMAKE_SOURCE_DIR}/dist
    DEPENDS ${VENV_PY}
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
    COMMENT "Gerando wheel em dist/"
    VERBATIM
)

# Executavel standalone. O modelo NAO e embutido: sao ~7 MB baixados no
# primeiro uso para o diretorio do usuario, mantendo o binario menor e o
# modelo atualizavel sem novo release.
add_custom_target(bundle
    COMMAND ${VENV_PY} -m pip install --quiet pyinstaller
    COMMAND ${VENV_PY} -m PyInstaller --noconfirm --clean packaging/gestos.spec
    DEPENDS ${VENV_PY}
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}
    COMMENT "Gerando executavel standalone em dist/"
    VERBATIM
)

add_custom_target(clean-all
    COMMAND ${CMAKE_COMMAND} -E rm -rf
            ${CMAKE_SOURCE_DIR}/dist
            ${CMAKE_SOURCE_DIR}/build
            ${CMAKE_SOURCE_DIR}/release
            ${CMAKE_SOURCE_DIR}/src/gestos.egg-info
    COMMENT "Removendo artefatos de build"
    VERBATIM
)
